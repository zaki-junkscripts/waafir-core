from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.contrib.auth.password_validation import validate_password
from ..models import CustomUser, DocumentAccess, UserBusinessProfile
from ..utils.error_handlers import handle_exception
from ..utils.messages import ErrorMessages, SuccessMessages
import logging
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from django.contrib.auth import get_user_model
from core.models import BusinessProfile
from django.db import transaction
from django.utils import timezone
from core.models import CompanyInvitation

logger = logging.getLogger(__name__)

User = get_user_model()

def login_view(request):    
    # If user is already authenticated
    if request.user.is_authenticated:
        # Store the original URL they were trying to access
        next_url = request.GET.get('next') or 'home'
        
        # Check if 2FA is required but not verified
        if request.user.two_factor_enabled and not request.session.get('2fa_verified', False):
            # Store the next URL in session for after 2FA
            request.session['next_url'] = next_url
            return redirect('two_factor_verification')
            
        # Check if onboarding is required
        if not request.user.is_onboarding_completed:
            return redirect(request.user.current_onboarding_url)
            
        return redirect(next_url)

    context = {
        'next': request.GET.get('next', ''),
        'email': ''
    }

    if request.method == 'POST':
        try:
            email = request.POST.get('email')
            password = request.POST.get('password')
            remember_me = request.POST.get('remember_me')
            
            context['email'] = email  # Preserve email in case of error
            
            if not email or not password:
                messages.error(request, ErrorMessages.CREDENTIALS_REQUIRED)
                return render(request, 'auth/login.html', context)
            
            # Try to get user by email and authenticate
            try:
                username = CustomUser.objects.get(email=email).username
                user = authenticate(request, username=username, password=password)
            except CustomUser.DoesNotExist:
                user = None
            
            if user is not None:
                login(request, user)
                if not remember_me:
                    request.session.set_expiry(0)
                
                # Get the next URL from either POST data or GET parameters
                next_url = request.POST.get('next') or request.GET.get('next') or 'home'
                
                # Handle 2FA if enabled
                if user.two_factor_enabled and not request.session.get('2fa_verified', False):
                    request.session['next_url'] = next_url
                    return redirect('two_factor_verification')
                
                # Handle onboarding if not completed
                if not user.is_onboarding_completed:
                    return redirect(user.current_onboarding_url)
                
                messages.success(request, SuccessMessages.LOGIN_SUCCESS)
                return redirect(next_url)
            else:
                messages.error(request, ErrorMessages.INVALID_CREDENTIALS)
                return render(request, 'auth/login.html', context)
        except Exception as e:
            handle_exception(request, e, ErrorMessages.LOGIN_FAILED)
            return render(request, 'auth/login.html', context)
    
    return render(request, 'auth/login.html', context)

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
                # Handle validation errors more cleanly
                if hasattr(e, 'error_list'):
                    for error in e.error_list:
                        if hasattr(error, 'messages'):
                            for message in error.messages:
                                messages.error(request, message)
                        else:
                            messages.error(request, str(error))
                else:
                    messages.error(request, str(e))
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
                    invitation = CompanyInvitation.objects.filter(
                        token=invitation_token,
                        email=email,
                        is_accepted=False
                    ).select_related('business_profile').first()
                    
                    if invitation and not invitation.is_expired:
                        # Get role from session or default to VIEWER
                        role = request.session.get(f'invitation_role_{invitation.token}', UserBusinessProfile.UserRole.VIEWER)
                        
                        # Create UserBusinessProfile entry with the invited role
                        UserBusinessProfile.objects.create(
                            user=user,
                            business_profile=invitation.business_profile,
                            role=role
                        )
                        
                        # Mark invitation as accepted
                        invitation.is_accepted = True
                        invitation.accepted_at = timezone.now()
                        invitation.save()
                        
                        # Store business profile info in session for NDA signing
                        request.session['pending_company_join'] = {
                            'business_profile_id': str(invitation.business_profile.id),
                            'company_name': invitation.business_profile.company_name
                        }
                        
                        # Log in the user
                        login(request, user)
                        messages.success(request, f'Please review and sign the NDA to join {invitation.business_profile.company_name}')
                        return redirect('onboarding_step_two')

            messages.success(request, SuccessMessages.REGISTRATION_SUCCESS)
            return redirect('login')
            
        except ValidationError as e:
            messages.error(request, str(e))
        except Exception as e:
            handle_exception(request, e)
            messages.error(request, ErrorMessages.REGISTRATION_FAILED)
    
    return render(request, 'auth/register.html', context)

def logout_view(request):
    try:
        request.session.flush()
        logout(request)
        messages.success(request, SuccessMessages.LOGOUT_SUCCESS)
    except Exception as e:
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
                        # Create UserBusinessProfile entry linking to existing business profile
                        UserBusinessProfile.objects.create(
                            user=user,
                            business_profile=business_profile,  # Use existing business profile
                            role=UserBusinessProfile.UserRole.MEMBER
                        )
            
        return Response({
            'message': 'User created successfully',
            'email': user.email
        }, status=status.HTTP_201_CREATED)
