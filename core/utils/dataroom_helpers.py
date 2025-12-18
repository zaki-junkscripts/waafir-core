"""
Dataroom helper utilities.

This module contains common helper functions for dataroom views to reduce code duplication.
"""

import logging
from django.shortcuts import redirect
from django.contrib import messages

from ..models import UserBusinessProfile, Dataroom
from ..permissions import can_view_dataroom_documents, can_modify_documents

logger = logging.getLogger(__name__)


def get_user_business_profile(request):
    """
    Get the active business profile for the current user.
    
    Args:
        request: The HTTP request object
        
    Returns:
        tuple: (user_business_profile, error_response)
               If successful, error_response is None.
               If failed, user_business_profile is None and error_response is a redirect.
    """
    try:
        active_profile_id = request.session.get('active_business_profile_id')
        
        if active_profile_id:
            user_business_profile = UserBusinessProfile.objects.select_related(
                'business_profile'
            ).filter(
                id=active_profile_id,
                user=request.user
            ).first()
            
            if not user_business_profile:
                # Clear invalid session data
                if 'active_business_profile_id' in request.session:
                    del request.session['active_business_profile_id']
                # Fallback to first profile
                user_business_profile = request.user.user_business_profiles.select_related(
                    'business_profile'
                ).first()
                if user_business_profile:
                    request.session['active_business_profile_id'] = str(user_business_profile.id)
        else:
            # Fallback to first profile if no active profile is set
            user_business_profile = request.user.user_business_profiles.select_related(
                'business_profile'
            ).first()
            if user_business_profile:
                request.session['active_business_profile_id'] = str(user_business_profile.id)
        
        if not user_business_profile:
            logger.warning(f"No business profile found for user {request.user.id}")
            messages.error(request, 'No business profile found')
            return None, redirect('home')
        
        return user_business_profile, None
        
    except Exception as e:
        logger.error(f"Error retrieving business profile for user {request.user.id}: {str(e)}")
        messages.error(request, 'Error retrieving your business profile')
        return None, redirect('home')


def get_dataroom_for_business_profile(business_profile):
    """
    Get or create a dataroom for the given business profile.
    
    Args:
        business_profile: The BusinessProfile object
        
    Returns:
        tuple: (dataroom, error_message)
               If successful, error_message is None.
               If failed, dataroom is None and error_message contains the error.
    """
    try:
        try:
            dataroom = Dataroom.objects.get(business_profile=business_profile)
        except Dataroom.DoesNotExist:
            # Create a dataroom if it doesn't exist
            dataroom = Dataroom.objects.create(
                name=f"{business_profile.company_name}'s Dataroom",
                business_profile=business_profile
            )
        return dataroom, None
    except Exception as e:
        logger.error(f"Error retrieving/creating dataroom for business profile {business_profile.id}: {str(e)}")
        return None, f"Error accessing dataroom: {str(e)}"


def check_dataroom_permissions(request, business_profile):
    """
    Check if the user has permission to view the dataroom.
    
    Args:
        request: The HTTP request object
        business_profile: The BusinessProfile object
        
    Returns:
        tuple: (has_view_permission, has_modify_permission, error_response)
               If has_view_permission is False, error_response contains a redirect.
    """
    try:
        if not can_view_dataroom_documents(request.user, business_profile):
            messages.error(
                request, 
                'You do not have permission to view this dataroom. '
                'Investor accounts cannot access the dataroom feature.'
            )
            return False, False, redirect('home')
        
        has_modify_permission = can_modify_documents(request.user, business_profile)
        return True, has_modify_permission, None
        
    except Exception as e:
        logger.error(
            f"Error checking permissions for user {request.user.id}, "
            f"business profile {business_profile.id}: {str(e)}"
        )
        messages.error(request, 'Error verifying permissions')
        return False, False, redirect('home')


def get_document_latest_version_number(document, version_override=None):
    """
    Get the latest version number for a document.
    
    Args:
        document: The Document object
        version_override: Optional version number to use instead of latest
        
    Returns:
        int: The version number to use
    """
    if version_override:
        try:
            return int(version_override)
        except (ValueError, TypeError):
            pass
    
    if document.latest_version:
        return document.latest_version.version_number
    return 1


def normalize_virtual_path(path: str) -> str:
    """
    Normalize a virtual folder path for transaction display.
    - Strips leading/trailing slashes and whitespace
    - Collapses multiple slashes
    """
    if path is None:
        return ""
    parts = [p.strip() for p in str(path).split('/') if p and p.strip()]
    return '/'.join(parts)

