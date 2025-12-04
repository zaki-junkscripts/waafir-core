from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.utils.translation import gettext_lazy as _
from core.models.otp_code import OTPCode
from core.views.twofactor import send_otp_email, resend_otp
from django.utils import timezone
from django.conf import settings
from core.middleware.rate_limit import login_rate_limit
from core.utils.ip_utils import get_client_ip
from django.core.cache import cache
from auditlog.models import LogEntry
from django.contrib.contenttypes.models import ContentType
from core.models import CustomUser
import logging

logger = logging.getLogger(__name__)

@csrf_protect
@never_cache
@login_rate_limit
def admin_login(request):
    """
    Custom admin login view that supports 2FA
    """
    # Handle logout request from 2FA page
    if request.method == 'POST' and request.POST.get('logout') == '1':
        request.session.flush()
        logout(request)
        messages.success(request, _('You have been successfully logged out.'))
        return redirect('admin_login')
        
    # If user is already authenticated and is staff, redirect to admin index
    if request.user.is_authenticated and (request.user.is_staff or request.user.is_superuser):
        if request.user.two_factor_enabled and not request.session.get('2fa_verified'):
            return redirect('admin_2fa')
        return redirect('admin:index')
    
    # Get the next URL for redirection after login
    next_url = request.GET.get('next', 'admin:index')
    
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        
        user = authenticate(request, username=username, password=password)
        
        if user is not None and user.is_superuser:
            # Reset login attempts on successful login
            ip = get_client_ip(request)
            cache_key = f"login_attempts:{ip}:{username}"
            lock_key = f"login_locked:{ip}:{username}"
            cache.delete(cache_key)
            cache.delete(lock_key)
            
            login(request, user)
            
            # Check if 2FA is enabled for the user
            if user.two_factor_enabled:
                # Generate and send OTP
                otp = OTPCode.generate_otp(user)
                send_otp_email(user, otp)
                
                # Store the next URL in session for after 2FA
                request.session['admin_next'] = next_url
                
                # Redirect to 2FA page
                return redirect('admin_2fa')
            
            # If 2FA is not enabled, redirect directly to next URL
            return redirect(next_url)
        else:
            # Determine failure reason and get user if exists
            ip_address = get_client_ip(request)
            existing_user = None
            failure_reason = None
            
            if user is None:
                messages.error(request, _('Invalid username or password'))
                failure_reason = 'Invalid username or password'
                # Try to get user by username for logging
                if username:
                    try:
                        existing_user = CustomUser.objects.get(username=username)
                    except CustomUser.DoesNotExist:
                        pass
            else:
                messages.error(request, _('Access denied. You do not have admin privileges.'))
                failure_reason = 'Access denied - not a superuser'
                existing_user = user
            
            # Create audit log entry for failed admin login attempt
            try:
                LogEntry.objects.create(
                    actor=existing_user,
                    action=3,
                    content_type=(
                        ContentType.objects.get_for_model(CustomUser)
                        if existing_user
                        else None
                    ),
                    object_id=str(existing_user.id) if existing_user else None,
                    object_repr=f"Failed admin login attempt - Username: {username} | Reason: {failure_reason} | IP: {ip_address}",
                )
            except Exception as e:
                # Don't let audit logging errors break the login flow
                logger.error(f"Error creating audit log for failed admin login: {e}")
    
    context = {
        'title': _('Log in'),
        'next': next_url,
    }
    
    return render(request, 'admin/login.html', context)

@never_cache
def admin_2fa(request):
    """
    Handle 2FA verification for admin users
    """
    # If user is not authenticated or not staff, redirect to login
    if not request.user.is_authenticated or not (request.user.is_staff or request.user.is_superuser):
        return redirect('admin_login')
    
    # Check if the 2FA page has expired
    two_fa_start_time = request.session.get('2fa_start_time')
    if two_fa_start_time:
        current_time = timezone.now().timestamp()
        elapsed_time = current_time - float(two_fa_start_time)
        timeout = getattr(settings, 'TWO_FACTOR_TIMEOUT', 10 * 60)  # Default 10 minutes
        if elapsed_time > timeout: 
            request.session.flush()
            logout(request)
            messages.error(request, _('Two-factor authentication session expired. Please login again.'))
            return redirect('admin_login')
    else:
        # Set the start time when first accessing 2FA page
        request.session['2fa_start_time'] = timezone.now().timestamp()
    
    # If 2FA is not enabled for this user, redirect to admin
    if not request.user.two_factor_enabled:
        request.session['2fa_verified'] = True
        return redirect('admin:index')
    
    # If user is already verified, redirect to admin
    if request.session.get('2fa_verified'):
        return redirect('admin:index')
    
    # Initialize 2FA messages list
    current_messages = []
    
    # Get any 2FA messages from session (from resend operation)
    if request.session.get('2fa_messages'):
        current_messages.extend(request.session.get('2fa_messages'))
        # Clear the session messages
        del request.session['2fa_messages']
        request.session.save()
    
    # Add any other Django messages that might be relevant
    storage = messages.get_messages(request)
    for message in storage:
        current_messages.append({
            'message': str(message),
            'tags': message.tags,
            'level': message.level,
            'type': 'other'  # Default type
        })
    
    if request.method == 'POST':
        code = request.POST.get('code', '').strip()
        otp = OTPCode.objects.filter(user=request.user, is_used=False).first()
        
        if otp and otp.verify_code(code):
            otp.is_used = True
            otp.save()
            request.session['2fa_verified'] = True
            
            # Clear 2FA timeout on successful verification
            if '2fa_start_time' in request.session:
                del request.session['2fa_start_time']
            
            # Get the next URL from session
            next_url = request.session.get('admin_next', 'admin:index')
            if 'admin_next' in request.session:
                del request.session['admin_next']
            
            return redirect(next_url)
        else:
            # Add error message to our context directly
            current_messages.append({
                'message': _('Invalid or expired verification code'),
                'tags': 'danger',
                'level': messages.ERROR,
                'type': '2fa'
            })
    
    # For GET requests or failed verification, check if OTP exists
    existing_otp = OTPCode.objects.filter(user=request.user, is_used=False).exists()
    
    if not existing_otp:
        # Generate and send OTP
        otp = OTPCode.generate_otp(request.user)
        send_otp_email(request.user, otp)
        # Add info message to our context directly
        current_messages.append({
            'message': _('A verification code has been sent to your email'),
            'tags': 'info',
            'level': messages.INFO,
            'type': '2fa'
        })
    
    context = {
        'title': _('Two-Factor Authentication'),
        '2fa_messages': current_messages,
        'is_2fa_page': True
    }
    
    return render(request, 'admin/two_factor.html', context)
