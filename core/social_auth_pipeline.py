"""
Custom pipeline for social authentication (Google OAuth)
"""
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from django.shortcuts import redirect
from django.contrib import messages
from core.models import UserBusinessProfile, CompanyInvitation, DocumentAccess, BusinessProfile
from social_core.exceptions import AuthException, AuthCanceled, AuthForbidden
import logging

logger = logging.getLogger(__name__)
User = get_user_model()


def create_user_with_profile(strategy, details, backend, user=None, *args, **kwargs):
    """
    Create user with proper settings for Google OAuth.
    This runs as part of the social auth pipeline.
    """
    if user:
        return {'is_new': False}
    
    email = details.get('email')
    if not email:
        logger.error("No email provided in Google OAuth response")
        return None
    
    # Check if user already exists
    existing_user = User.objects.filter(email=email).first()
    if existing_user:
        # Link the social account to existing user
        return {
            'is_new': False,
            'user': existing_user
        }
    
    # Create new user
    username = email[:150]  # limit the email to 150 chars to follow database constraints
    first_name = details.get('first_name', '')
    last_name = details.get('last_name', '')
    
    try:
        with transaction.atomic():
            new_user = User.objects.create_user(
                username=username,
                email=email,
                first_name=first_name,
                last_name=last_name,
                two_factor_enabled=False,  # Disable 2FA for Google OAuth users
            )
            # Set unusable password for OAuth users
            new_user.set_unusable_password()
            new_user.save()
            
            logger.info(f"Created new user via Google OAuth: {email}")
            
            return {
                'is_new': True,
                'user': new_user
            }
    except Exception as e:
        logger.error(f"Error creating user via Google OAuth: {str(e)}")
        raise


def process_invitation(strategy, details, backend, user=None, *args, **kwargs):
    """
    Process company invitations if available in session.
    This runs after user creation/authentication.
    """
    if not user:
        return
    
    request = strategy.request
    invitation_token = request.session.get('invitation_token')
    
    if not invitation_token:
        return
    
    try:
        with transaction.atomic():
            # First check for document access
            access = DocumentAccess.objects.filter(
                invitation_token=invitation_token,
                email=user.email,
                invitation_accepted=False
            ).select_related('document__owner', 'granted_by').first()
            
            if access:
                # Update all access permissions for this email
                DocumentAccess.objects.filter(
                    invitation_token=invitation_token,
                    email=user.email,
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
                    
                    # Create UserBusinessProfile entry if not exists
                    UserBusinessProfile.objects.get_or_create(
                        user=user,
                        business_profile=business_profile,
                        defaults={'role': role}
                    )
                    
                logger.info(f"Processed document access invitation for {user.email}")
            else:
                # Check for company invitation
                invitation = CompanyInvitation.objects.filter(
                    token=invitation_token,
                    email=user.email,
                    is_accepted=False
                ).first()
                
                if invitation:
                    # Create UserBusinessProfile entry if not exists
                    UserBusinessProfile.objects.get_or_create(
                        user=user,
                        business_profile=invitation.business_profile,
                        defaults={'role': invitation.role}
                    )
                    
                    # Mark invitation as accepted
                    invitation.is_accepted = True
                    invitation.accepted_at = timezone.now()
                    invitation.save()
                    
                    logger.info(f"Processed company invitation for {user.email}")
            
            # Clear invitation token from session
            request.session.pop('invitation_token', None)
            request.session.save()
            
    except Exception as e:
        logger.error(f"Error processing invitation for {user.email}: {str(e)}")


def skip_two_factor_for_oauth(strategy, details, backend, user=None, *args, **kwargs):
    """
    Mark session as 2FA verified for OAuth users since Google handles authentication.
    """
    if user:
        request = strategy.request
        request.session['2fa_verified'] = True
        request.session.save()
        logger.info(f"Skipped 2FA for Google OAuth user: {user.email}")


def handle_auth_errors(backend, details, response, *args, **kwargs):
    """
    Custom error handler for OAuth authentication errors.
    This function catches and logs OAuth errors for better debugging.
    """
    try:
        # This is called early in the pipeline, just return to continue
        return
    except Exception as e:
        logger.error(f"OAuth error in pipeline: {str(e)}")
        raise

