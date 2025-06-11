from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.contrib.auth.password_validation import validate_password
from ..models import CustomUser, DocumentAccess, UserBusinessProfile
from ..utils.error_handlers import handle_exception, add_validation_errors_to_messages
from ..utils.messages import ErrorMessages, SuccessMessages
from ..middleware.rate_limit import login_rate_limit
from ..utils.ip_utils import get_client_ip
from django.core.cache import cache
import logging
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from django.contrib.auth import get_user_model
from core.models import BusinessProfile
from django.db import transaction
from django.utils import timezone
from core.models import CompanyInvitation
from django.utils.crypto import get_random_string
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.cache import never_cache

logger = logging.getLogger(__name__)

User = get_user_model()

@login_rate_limit
def login_view(request):
    # If the user is already authenticated, redirect them to home page
    if request.user.is_authenticated:
        # Check if this is an admin login
        next_url = request.GET.get('next', None)
        if next_url and next_url.startswith('/admin/'):
            return redirect(next_url)
        return redirect('home')
    
    next_url = request.GET.get('next', None)
    login_failed = False
    
    if request.method == 'POST':
        email = request.POST.get('email')
        password = request.POST.get('password')
        
        # Try to authenticate with the email as username
        user = authenticate(request, username=email, password=password)
        
        if user is not None:
            # Reset login attempts on successful login
            ip = get_client_ip(request)
            cache_key = f"login_attempts:{ip}:{email}"
            lock_key = f"login_locked:{ip}:{email}"
            cache.delete(cache_key)
            cache.delete(lock_key)
            
            login(request, user)
            messages.success(request, 'Login successful!')
            
            # Check if user has pending invitations
            pending_invitations_count = CompanyInvitation.objects.filter(
                email=user.email,
                is_accepted=False,
                expires_at__gt=timezone.now()
            ).count()
            
            if pending_invitations_count > 0:
                messages.info(request, f"You have {pending_invitations_count} pending organization invitations. Please review them on the home page.")
            
            # Check onboarding status
            if not user.is_onboarding_completed:
                # Redirect to appropriate onboarding step
                return redirect(user.current_onboarding_url)
            
            # Check if 2FA is enabled
            if user.two_factor_enabled and not request.session.get('is_verified'):
                # Generate and send OTP
                otp = generate_and_send_otp(user)
                request.session['otp'] = otp
                request.session['otp_user_id'] = user.id
                request.session['otp_creation_time'] = timezone.now().timestamp()
                if next_url:
                    request.session['next_url'] = next_url
                return redirect('two_factor_verification')
            
            if next_url:
                return redirect(next_url)
            return redirect('home')
        else:
            login_failed = True
            messages.error(request, 'Invalid email or password.')
    
    return render(request, 'auth/login.html', {'login_failed': login_failed})

def register_view(request):
    # Get invitation token from query params
    invitation_token = request.GET.get('token')
    
    # Store form data to pass back to template
    context = {
        'form_data': {
            'first_name': '',
            'last_name': '',
            'email': ''
        }
    }
    
    # If there's an invitation token, get company info
    if invitation_token:
        invitation = CompanyInvitation.objects.filter(
            token=invitation_token,
            is_accepted=False
        ).select_related('business_profile', 'invited_by').first()
        
        if invitation and not invitation.is_expired:
            context['company_info'] = {
                'company_name': invitation.business_profile.company_name,
                'invited_by': invitation.invited_by.get_full_name() or invitation.invited_by.email,
                'token': invitation_token
            }
            context['form_data']['email'] = invitation.email
    
    if request.method == 'POST':
        try:
            first_name = request.POST.get('first_name')
            last_name = request.POST.get('last_name')
            email = request.POST.get('email')
            password1 = request.POST.get('password1')
            password2 = request.POST.get('password2')
            invitation_token = request.POST.get('invitation_token')

            # Update context with submitted values
            context['form_data'].update({
                'first_name': first_name,
                'last_name': last_name,
                'email': email
            })

            # Validation checks
            if not all([first_name, last_name, email, password1, password2]):
                raise ValidationError(ErrorMessages.ALL_FIELDS_REQUIRED)

            if password1 != password2:
                raise ValidationError(ErrorMessages.PASSWORDS_MISMATCH)

            if CustomUser.objects.filter(email=email).exists():
                raise ValidationError(ErrorMessages.EMAIL_EXISTS)
                
            # Validate password against all validators
            try:
                validate_password(password1)
            except ValidationError as e:
                # Use our custom validation error handler
                add_validation_errors_to_messages(request, e)
                return render(request, 'auth/register.html', context)

            # Create user with email as username
            with transaction.atomic():
                user = CustomUser.objects.create_user(
                    username=email,  # Use email as username
                    email=email,
                    password=password1,
                    first_name=first_name,
                    last_name=last_name,
                    two_factor_enabled=True
                )

                # If there's an invitation token, process it
                if invitation_token:
                    # First check for document access
                    access = DocumentAccess.objects.filter(
                        invitation_token=invitation_token,
                        email=email,
                        invitation_accepted=False
                    ).select_related('document__owner', 'granted_by').first()
                    
                    if access:
                        # Update all access permissions for this email
                        DocumentAccess.objects.filter(
                            email=email,
                            invitation_accepted=False
                        ).update(
                            access_granted_user=user,
                            invitation_accepted=True
                        )
                        
                        # Get business profile by owner ID
                        business_profile = BusinessProfile.objects.filter(
                            owner_id=access.granted_by_id
                        ).first()
                        
                        if business_profile:
                            # Get the role from session or fallback to VIEWER
                            role = self.request.session.get(
                                f'invitation_role_{invitation_token}', 
                                UserBusinessProfile.UserRole.VIEWER
                            )
                            
                            # Create UserBusinessProfile entry linking to existing business profile
                            UserBusinessProfile.objects.create(
                                user=user,
                                business_profile=business_profile,
                                role=role  # Use the role from session instead of hardcoding
                            )
                    else:
                        # Check for company invitation
                        invitation = CompanyInvitation.objects.filter(
                            token=invitation_token,
                            email=email,
                            is_accepted=False
                        ).first()
                        
                        if invitation:
                            # Get role from invitation model
                            role = invitation.role
                            
                            # Create UserBusinessProfile entry
                            UserBusinessProfile.objects.create(
                                user=user,
                                business_profile=invitation.business_profile,
                                role=role
                            )
                            
                            # Mark invitation as accepted
                            invitation.is_accepted = True
                            invitation.accepted_at = timezone.now()
                            invitation.save()

            messages.success(request, SuccessMessages.REGISTRATION_SUCCESS)
            return redirect('login')
            
        except ValidationError as e:
            add_validation_errors_to_messages(request, e)
        except Exception as e:
            handle_exception(request, e)
            messages.error(request, ErrorMessages.REGISTRATION_FAILED)
    
    return render(request, 'auth/register.html', context)

@csrf_protect
@never_cache
def logout_view(request):
    if request.method != 'POST':
        return redirect('home')
        
    try:
        # Clear any existing messages before logout
        storage = messages.get_messages(request)
        # Iterate through messages to mark them as read
        for _ in storage:
            pass
        # Clear the storage
        storage.used = True
        
        # Now perform logout
        # Get CSRF token before clearing session
        csrf_token = request.META.get('CSRF_COOKIE', None)
        
        # Clear the session first
        request.session.flush()
        
        # Then perform logout
        logout(request)
        
        # Set success message
        messages.success(request, SuccessMessages.LOGOUT_SUCCESS)
        
        response = redirect('login')
        
        # If we had a CSRF token, clear it properly
        if csrf_token:
            response.delete_cookie('csrftoken')
            
        return response
        
    except Exception as e:
        logger.error(f"Logout error: {str(e)}")
        handle_exception(request, e, ErrorMessages.LOGOUT_ERROR)
        return redirect('login')

class SignupView(APIView):
    def post(self, request):
        email = request.data.get('email')
        password = request.data.get('password')
        first_name = request.data.get('first_name')
        last_name = request.data.get('last_name')
        invitation_token = request.data.get('invitation_token')
        
        if not all([email, password]):
            return Response({
                'error': 'Email and password are required'
            }, status=status.HTTP_400_BAD_REQUEST)
            
        if User.objects.filter(email=email).exists():
            return Response({
                'error': 'User with this email already exists'
            }, status=status.HTTP_400_BAD_REQUEST)
            
        with transaction.atomic():
            # Create the user
            user = User.objects.create_user(
                username=email,
                email=email,
                password=password,
                first_name=first_name,
                last_name=last_name
            )
            
            # If there's an invitation token, process it
            if invitation_token:
                # First check for document access
                access = DocumentAccess.objects.filter(
                    invitation_token=invitation_token,
                    email=email,
                    invitation_accepted=False
                ).select_related('document__owner', 'granted_by').first()
                
                if access:
                    # Update all access permissions for this email
                    DocumentAccess.objects.filter(
                        email=email,
                        invitation_accepted=False
                    ).update(
                        access_granted_user=user,
                        invitation_accepted=True
                    )
                    
                    # Get business profile by owner ID
                    business_profile = BusinessProfile.objects.filter(
                        owner_id=access.granted_by_id
                    ).first()
                    
                    if business_profile:
                        # Get the role from session or fallback to VIEWER
                        role = self.request.session.get(
                            f'invitation_role_{invitation_token}', 
                            UserBusinessProfile.UserRole.VIEWER
                        )
                        
                        # Create UserBusinessProfile entry linking to existing business profile
                        UserBusinessProfile.objects.create(
                            user=user,
                            business_profile=business_profile,
                            role=role  # Use the role from session instead of hardcoding
                        )
                else:
                    # Check for company invitation
                    invitation = CompanyInvitation.objects.filter(
                        token=invitation_token,
                        email=email,
                        is_accepted=False
                    ).first()
                    
                    if invitation:
                        # Get role from invitation model
                        role = invitation.role
                        
                        # Create UserBusinessProfile entry
                        UserBusinessProfile.objects.create(
                            user=user,
                            business_profile=invitation.business_profile,
                            role=role
                        )
                        
                        # Mark invitation as accepted
                        invitation.is_accepted = True
                        invitation.accepted_at = timezone.now()
                        invitation.save()

            return Response({
                'message': 'User created successfully',
                'email': user.email
            }, status=status.HTTP_201_CREATED)

def generate_and_send_otp(user):
    # Implement the logic to generate and send OTP to the user's email
    # This is a placeholder and should be replaced with the actual implementation
    otp = get_random_string(length=6)
    # Send OTP to the user's email
    return otp
