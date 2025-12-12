from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.contrib.auth.password_validation import validate_password
from ..models import CustomUser, DocumentAccess, UserBusinessProfile
from ..utils.error_handlers import handle_exception, add_validation_errors_to_messages
from ..utils.validators import validate_email_address, validate_text_field
from ..utils.messages import ErrorMessages, SuccessMessages
from ..middleware.rate_limit import login_rate_limit
from ..utils.ip_utils import get_client_ip
from django.core.cache import cache
from auditlog.models import LogEntry
from django.contrib.contenttypes.models import ContentType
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
from enum import Enum

logger = logging.getLogger(__name__)

User = get_user_model()


class InvitationType(str, Enum):
    """Enum for invitation types"""
    COMPANY = 'company'
    TRANSACTION = 'transaction'

@login_rate_limit
def login_view(request):
    # If the user is already authenticated, redirect them to dashboard
    if request.user.is_authenticated:
        # Check if this is an admin login
        next_url = request.GET.get('next', None)
        if next_url and next_url.startswith('/admin/'):
            return redirect(next_url)
        return redirect('dashboard')

    # Clear any stale messages from previous sessions on GET request only
    # Don't clear messages on POST requests as they might contain important feedback
    if request.method == 'GET':
        storage = messages.get_messages(request)
        # Mark all existing messages as used to clear them
        for _ in storage:
            pass
        storage.used = True

    next_url = '/'
    login_failed = False
    email = ''  # Initialize email to preserve it on form errors
    field_errors = {}  # Initialize field errors

    if request.method == 'POST':
        email = request.POST.get('email', '').strip()
        password = request.POST.get('password', '').strip()

        # Basic validation
        if not email or not password:
            login_failed = True
            messages.error(request, 'Both email and password are required.')
            return render(request, 'auth/login.html', {
                'login_failed': login_failed,
                'email': email,
                'next': next_url
            })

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
            return redirect('dashboard')
        else:
            login_failed = True
            # Log failed authentication attempt for debugging
            ip_address = get_client_ip(request)
            logger.warning(f"Failed login attempt for email: {email} from IP: {ip_address}")

            # Initialize field errors
            field_errors = {}
            existing_user = None
            failure_reason = None

            # Check if user exists to provide specific field errors
            try:
                existing_user = CustomUser.objects.get(email=email)
                logger.warning(f"User exists but authentication failed: email={email}, username={existing_user.username}, is_active={existing_user.is_active}")
                if not existing_user.is_active:
                    field_errors['email'] = 'Your account has been deactivated. Please contact support.'
                    messages.error(request, 'Your account has been deactivated. Please contact support.')
                    failure_reason = 'Account deactivated'
                else:
                    # User exists but password is incorrect
                    field_errors['password'] = 'Incorrect password. Please try again.'
                    messages.error(request, 'Invalid login credentials. Please check your email and password.')
                    failure_reason = 'Incorrect password'
            except CustomUser.DoesNotExist:
                logger.warning(f"Login failed - user does not exist: {email}")
                # Email doesn't exist in our system
                field_errors['email'] = 'Please enter correct email address.'
                messages.error(request, 'Invalid login credentials. Please check your email and password.')
                failure_reason = 'User does not exist'
            except Exception as e:
                logger.error(f"Error checking user existence during login: {str(e)}")
                # Generic error for any unexpected issues
                field_errors['email'] = 'Unable to verify email address. Please try again.'
                messages.error(request, 'Login error. Please try again.')
                failure_reason = f'Error: {str(e)}'

            # Create audit log entry for failed login attempt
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
                    object_repr=f"Failed login attempt - Email: {email} | Reason: {failure_reason} | IP: {ip_address}",
                )

            except Exception as e:
                # Don't let audit logging errors break the login flow
                logger.error(f"Error creating audit log for failed login: {e}")

    return render(request, 'auth/login.html', {
        'login_failed': login_failed,
        'email': email,
        'next': next_url,
        'field_errors': field_errors
    })

def register_view(request):
    # Get invitation token and type from query params
    invitation_token = request.GET.get('token')
    invitation_type = request.GET.get('type', InvitationType.COMPANY.value)
    
    # Store form data to pass back to template
    context = {
        'form_data': {
            'first_name': '',
            'last_name': '',
            'email': ''
        },
        'field_errors': {}
    }
    
    # If there's an invitation token, get invitation info
    if invitation_token:
        if invitation_type == InvitationType.TRANSACTION.value:
            # Check for transaction access invitation
            from core.models import TransactionAccess
            transaction_access = TransactionAccess.objects.filter(
                invitation_token=invitation_token,
                invitation_accepted=False
            ).select_related('transaction', 'transaction__startup', 'granted_by').first()
            
            if transaction_access:
                context['transaction_info'] = {
                    'transaction_name': str(transaction_access.transaction),
                    'company_name': transaction_access.transaction.startup.company_name,
                    'invited_by': transaction_access.granted_by.get_full_name() or transaction_access.granted_by.email,
                    'token': invitation_token,
                    'type': InvitationType.TRANSACTION.value
                }
                context['form_data']['email'] = transaction_access.email or ''
                context['invitation_type'] = InvitationType.TRANSACTION.value
        else:
            # Check for company invitation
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
            invitation_type = request.POST.get('invitation_type', InvitationType.COMPANY.value)

            # Update context with submitted values
            context['form_data'].update({
                'first_name': first_name,
                'last_name': last_name,
                'email': email
            })
            context['field_errors'] = {}

            # Validation checks (populate per-field helper text)
            required_fields = {
                'first_name': first_name,
                'last_name': last_name,
                'email': email,
                'password1': password1,
                'password2': password2,
            }
            for field_name, field_value in required_fields.items():
                if not field_value:
                    context['field_errors'][field_name] = 'This field is required.'
            if context['field_errors']:
                return render(request, 'auth/register.html', context)

            # Email format validation
            try:
                validate_email_address(email)
            except ValidationError as e:
                context['field_errors']['email'] = ' '.join(e.messages) if hasattr(e, 'messages') else str(e)
                return render(request, 'auth/register.html', context)

            # Validate first name - only allowed characters
            try:
                validate_text_field(first_name, 'First name', field_type='name')
            except ValidationError as e:
                context['field_errors']['first_name'] = ' '.join(e.messages) if hasattr(e, 'messages') else str(e)
                return render(request, 'auth/register.html', context)

            # Validate last name - only allowed characters
            try:
                validate_text_field(last_name, 'Last name', field_type='name')
            except ValidationError as e:
                context['field_errors']['last_name'] = ' '.join(e.messages) if hasattr(e, 'messages') else str(e)
                return render(request, 'auth/register.html', context)

            if password1 != password2:
                context['field_errors']['password1'] = 'Passwords do not match.'
                context['field_errors']['password2'] = 'Passwords do not match.'
                return render(request, 'auth/register.html', context)

            if CustomUser.objects.filter(email=email).exists():
                context['field_errors']['email'] = ErrorMessages.EMAIL_EXISTS
                return render(request, 'auth/register.html', context)
                
            # Validate password against all validators
            try:
                validate_password(password1)
            except ValidationError as e:
                # Show password validation errors under password helper text
                context['field_errors']['password1'] = ' '.join(e.messages)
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
                    if invitation_type == InvitationType.TRANSACTION.value:
                        # Handle transaction access invitation
                        from core.models import TransactionAccess
                        transaction_access = TransactionAccess.objects.filter(
                            invitation_token=invitation_token,
                            email=email,
                            invitation_accepted=False
                        ).first()
                        
                        if transaction_access:
                            # Store transaction invitation token in session for onboarding
                            # User will need to create investor business profile during onboarding
                            request.session['transaction_invitation_token'] = invitation_token
                            request.session['transaction_invitation_email'] = email
                            request.session.save()
                            # Don't mark as accepted yet - will be done after onboarding
                    else:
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
                                role = request.session.get(
                                    f'invitation_role_{invitation_token}', 
                                    UserBusinessProfile.UserRole.VIEWER
                                )
                                
                                # Create UserBusinessProfile entry linking to existing business profile
                                UserBusinessProfile.objects.create(
                                    user=user,
                                    business_profile=business_profile,
                                    role=role  # Use the role from session instead of hardcoding
                                )
                                
                                # Update subscription usage tracking
                                try:
                                    from core.models import Subscription
                                    subscription = business_profile.subscription
                                    subscription.update_usage('user_added')
                                except Subscription.DoesNotExist:
                                    pass  # No subscription, skip tracking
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
            
            # If user has transaction invitation, redirect to onboarding instead of login
            if invitation_type == InvitationType.TRANSACTION.value and request.session.get('transaction_invitation_token'):
                return redirect('onboarding_step_one')
            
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
    try:
        # Clear any existing messages before logout
        storage = messages.get_messages(request)
        # Iterate through messages to mark them as read and clear them completely
        for _ in storage:
            pass
        # Clear the storage
        storage.used = True
        
        # Store the logout success message BEFORE clearing session
        # This ensures the message is available on the next page load
        from django.contrib.messages.storage.fallback import FallbackStorage
        from django.contrib.messages import constants
        
        # Get CSRF token before clearing session
        csrf_token = request.META.get('CSRF_COOKIE', None)
        
        # Perform logout first
        logout(request)
        
        # Clear the session after logout to ensure proper cleanup
        request.session.flush()
        
        response = redirect('login')
        
        # If we had a CSRF token, clear it properly
        if csrf_token:
            response.delete_cookie('csrftoken')
        
        # Add cache control headers to prevent browser caching of the logout state
        response['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        response['Pragma'] = 'no-cache'
        response['Expires'] = '0'
            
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
                        
                        # Update subscription usage tracking
                        try:
                            from core.models import Subscription
                            subscription = invitation.business_profile.subscription
                            subscription.update_usage('user_added')
                        except Subscription.DoesNotExist:
                            pass  # No subscription, skip tracking
                        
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
