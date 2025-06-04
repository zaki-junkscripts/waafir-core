from django.shortcuts import render, redirect
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.conf import settings
from core.models.otp_code import OTPCode
from django.contrib import messages
from ..utils.theme import ThemeColors
import logging
from datetime import datetime, timedelta
from django.utils import timezone
from ..models import UserBusinessProfile
from django.contrib.auth import logout

logger = logging.getLogger(__name__)

def send_otp_email(user, otp_code):
    try:
        subject = 'Two-Factor Authentication Code'
        
        # Prepare theme colors for the template
        theme_context = {
            'theme': {
                'colors': {
                    'primary': ThemeColors.PRIMARY,
                    'primary_light': ThemeColors.PRIMARY_LIGHT,
                    'primary_dark': ThemeColors.PRIMARY_DARK,
                    'gray_text': ThemeColors.GRAY_TEXT,
                    'gray_light': ThemeColors.GRAY_LIGHT,
                    'gray_lighter': ThemeColors.GRAY_LIGHTER,
                    'white': ThemeColors.WHITE,
                    'border': ThemeColors.BORDER,
                    'background': ThemeColors.BACKGROUND,
                }
            }
        }
        
        # Render HTML email with complete context
        context = {
            'user': user,
            'otp_code': otp_code.plain_code,
            'year': datetime.now().year,
            **theme_context  # Include theme colors
        }
        
        html_message = render_to_string('emails/two_factor_otp.html', context)
        
        # Plain text version
        plain_message = f'Your verification code is: {otp_code.plain_code}\nThis code will expire in 10 minutes.'
        
        from_email = settings.DEFAULT_FROM_EMAIL
        recipient_list = [user.email]

        result = send_mail(
            subject=subject,
            message=plain_message,
            from_email=from_email,
            recipient_list=recipient_list,
            html_message=html_message,
            fail_silently=False
        )

        if result == 1:
            logger.info("✓ Email sent successfully!")
        else:
            logger.error(f"✗ Email sending failed. Result: {result}")

    except Exception as e:
        logger.error(f"Error sending OTP email: {str(e)}")
        raise

def two_factor_verification(request):
    # Check if request is coming from admin route
    is_admin_route = request.path.startswith('/admin/')
    redirect_url = 'admin:index' if is_admin_route else 'home'
    logger.info(f"2FA View - User: {request}, Authenticated: {request.user.is_authenticated}")
    
    # If user is not authenticated, redirect to login
    if not request.user.is_authenticated:
        logger.info("2FA View - User not authenticated, redirecting to login")
        return redirect('login')

    # Check if the 2FA page has expired
    two_fa_start_time = request.session.get('2fa_start_time')
    if two_fa_start_time:
        current_time = timezone.now().timestamp()
        elapsed_time = current_time - float(two_fa_start_time)
        timeout = getattr(settings, 'TWO_FACTOR_TIMEOUT', 10 * 60)  # Default 10 minutes
        if elapsed_time > timeout:
            # Clear session and redirect to login
            logger.info("2FA View - 2FA page expired, redirecting to login")
            request.session.flush()
            logout(request)
            messages.error(request, 'Two-factor authentication session expired. Please login again.')
            return redirect('login')
    else:
        # Set the start time when first accessing 2FA page
        request.session['2fa_start_time'] = timezone.now().timestamp()

    # If 2FA is not enabled for this user, mark as verified and redirect
    if not request.user.two_factor_enabled:
        logger.info("2FA View - 2FA not enabled for user, marking as verified")
        request.session['2fa_verified'] = True
        request.session.save()
        return redirect(redirect_url)
    
    # If user is already verified, redirect to home
    if request.session.get('2fa_verified', False):
        logger.info("2FA View - User already verified, redirecting to home")
        return redirect(redirect_url)

    # Early business profile check - ensure we have an active profile set
    # This pre-emptively sets the business profile, avoiding the error message
    try:
        user_business_profile = UserBusinessProfile.objects.filter(
            user=request.user
        ).select_related('business_profile').first()
        
        if user_business_profile:
            logger.info(f"2FA View - Pre-emptively setting active business profile: {user_business_profile.id} for user {request.user.email}")
            request.session['active_business_profile_id'] = str(user_business_profile.id)
            request.session.save()
    except Exception as e:
        logger.error(f"2FA View - Error in early business profile check: {str(e)}")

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
    
    try:
        # Handle POST request (OTP verification)
        if request.method == 'POST':
            code = request.POST.get('code', '').strip()
            otp = OTPCode.objects.filter(user=request.user, is_used=False).first()
            
            if otp and otp.verify_code(code):
                logger.info("2FA View - Valid OTP provided, marking as verified")
                otp.is_used = True
                otp.save()
                request.session['2fa_verified'] = True
                
                # Clear 2FA timeout on successful verification
                if '2fa_start_time' in request.session:
                    del request.session['2fa_start_time']
                
                # Get the user's first business profile and set it as active in session
                try:
                    user_business_profile = UserBusinessProfile.objects.filter(
                        user=request.user
                    ).select_related('business_profile').first()
                    
                    if user_business_profile:
                        logger.info(f"2FA View - Setting active business profile: {user_business_profile.id} for user {request.user.email}")
                        request.session['active_business_profile_id'] = str(user_business_profile.id)
                except Exception as e:
                    logger.error(f"2FA View - Error setting active business profile: {str(e)}")
                
                request.session.save()
                return redirect(redirect_url)
            else:
                logger.warning("2FA View - Invalid OTP provided")
                # Add this message to our context directly rather than using Django messages
                current_messages.append({
                    'message': 'Invalid or expired code. Please try again.',
                    'tags': 'danger',
                    'level': messages.ERROR,
                    'type': '2fa'  # Mark as 2FA related message
                })
        
        # For GET requests or failed POST requests
        # Generate and send OTP if none exists
        existing_otp = OTPCode.objects.filter(user=request.user, is_used=False).exists()
        
        if not existing_otp:
            otp = OTPCode.generate_otp(request.user)
            send_otp_email(request.user, otp)
            # Add this message to our context directly
            current_messages.append({
                'message': 'A verification code has been sent to your email.',
                'tags': 'info',
                'level': messages.INFO,
                'type': '2fa'  # Mark as 2FA related message
            })
        
        # Create a context with only 2FA-related messages and a flag for the template
        context = {
            '2fa_messages': current_messages,
            'is_2fa_page': True  # Flag to let the template know we're on 2FA page
        }
        return render(request, 'auth/two_factor.html', context)
        
    except Exception as e:
        logger.error(f"2FA View - Error: {str(e)}")
        messages.error(request, 'An error occurred. Please try again.')
        return redirect('login')

def resend_otp(request):
    logger.info(f"Resend OTP View - User: {request.path}, Authenticated: {request.user.is_authenticated}")
    redirect_url = '/admin/2fa' if request.path.startswith('/admin/') else 'two_factor_verification'
    logger.info(f"Resend OTP View - Redirect URL: {redirect_url}")
    if not request.user.is_authenticated:
        logger.info("Resend OTP View - User not authenticated, redirecting to login")
        return redirect('login')
    
    if not request.user.two_factor_enabled:
        logger.info("Resend OTP View - 2FA not enabled, redirecting to home")
        return redirect('home')
    
    try:
        logger.info("Resend OTP View - Generating new OTP")
        otp = OTPCode.generate_otp(request.user)
        send_otp_email(request.user, otp)
        logger.info(f"Resend OTP View - OTP: {otp.plain_code}")
        
        # Use custom session storage for 2FA related messages
        if not request.session.get('2fa_messages'):
            request.session['2fa_messages'] = []
            
        request.session['2fa_messages'] = [{
            'message': 'A new verification code has been sent to your email.',
            'tags': 'success',
            'type': '2fa'
        }]
        request.session.save()
    except Exception as e:
        logger.error(f"Resend OTP View - Error: {str(e)}")
        if not request.session.get('2fa_messages'):
            request.session['2fa_messages'] = []
            
        request.session['2fa_messages'] = [{
            'message': 'Failed to send verification code. Please try again.',
            'tags': 'danger',
            'type': '2fa'
        }]
        request.session.save()
    
    return redirect(redirect_url)
