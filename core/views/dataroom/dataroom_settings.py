"""
Dataroom settings and configuration views.
These views handle document settings, toggles, and storage information.
"""
from django.shortcuts import get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.core.exceptions import PermissionDenied
import logging

from core.models import Document, DocumentAccess
from core.models.user_business_profile import UserBusinessProfile
from core.permissions import can_modify_documents

logger = logging.getLogger(__name__)


@login_required(login_url='login')
def toggle_encryption(request, document_id):
    """Toggle encryption status for a document"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    document = get_object_or_404(Document, id=document_id)
    
    # Get business profile from dataroom
    business_profile = document.dataroom.business_profile
    
    # Check role-based permissions (Owners, Admins, Editors can modify)
    has_role_permission = can_modify_documents(request.user, business_profile)
    
    # Check direct document permissions
    has_direct_permission = document.owner == request.user
    
    if not (has_role_permission or has_direct_permission):
        raise PermissionDenied("You don't have permission to modify this document. Only Owners, Admins, and Editors can change document settings.")
    
    document.encrypted = not document.encrypted
    document.save()
    
    return JsonResponse({
        'id': str(document.id),
        'encrypted': document.encrypted
    })


@login_required(login_url='login')
def toggle_watermark(request, document_id):
    """Toggle watermark status for a document"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    document = get_object_or_404(Document, id=document_id)
    
    # Get business profile from dataroom
    business_profile = document.dataroom.business_profile
    
    # Check role-based permissions (Owners, Admins, Editors can modify)
    has_role_permission = can_modify_documents(request.user, business_profile)
    
    # Check direct document permissions
    has_direct_permission = document.owner == request.user
    
    if not (has_role_permission or has_direct_permission):
        raise PermissionDenied("You don't have permission to modify this document. Only Owners, Admins, and Editors can change document settings.")
    
    document.watermark_enabled = not document.watermark_enabled
    document.save()
    
    return JsonResponse({
        'id': str(document.id),
        'watermark_enabled': document.watermark_enabled
    })


@login_required(login_url='login')
def check_print_permission(request, document_id):
    """Check if user has permission to print a document"""
    document = get_object_or_404(Document, id=document_id)
    
    # Check if user has access to print
    has_permission = document.owner == request.user or DocumentAccess.objects.filter(
        document=document,
        access_granted_user=request.user,
        can_print=True
    ).exists()
    
    if not has_permission:
        return JsonResponse({
            'error': 'You don\'t have permission to print this document'
        }, status=403)
    
    return JsonResponse({
        'can_print': True,
        'document_name': document.document_name
    })


@login_required(login_url='login')
def get_storage_info(request):
    """Get current storage information for the dataroom"""
    try:
        # Get user's business profile
        active_profile_id = request.session.get('active_business_profile_id')
        if active_profile_id:
            user_business_profile = UserBusinessProfile.objects.select_related('business_profile').filter(
                id=active_profile_id,
                user=request.user
            ).first()
            
            if not user_business_profile:
                if 'active_business_profile_id' in request.session:
                    del request.session['active_business_profile_id']
                user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
                if user_business_profile:
                    request.session['active_business_profile_id'] = str(user_business_profile.id)
        else:
            user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
            if user_business_profile:
                request.session['active_business_profile_id'] = str(user_business_profile.id)
        
        if not user_business_profile:
            return JsonResponse({'error': 'No business profile found'}, status=400)
        
        dataroom = user_business_profile.business_profile.dataroom
        
        # Return raw byte values for storage calculations
        return JsonResponse({
            'used_storage': dataroom.used_storage,  # Raw bytes
            'storage_limit': dataroom.get_effective_storage_limit(),  # Raw bytes
            'max_file_size': dataroom.get_effective_max_file_size(),  # Raw bytes
            'storage_percentage': dataroom.effective_storage_percentage,
            'used_storage_formatted': dataroom.used_storage_formatted,
            'storage_limit_formatted': dataroom.effective_storage_limit_formatted,
            'max_file_size_formatted': dataroom.effective_max_file_size_formatted
        })
    except Exception as e:
        logger.error(f"Error getting storage info: {str(e)}")
        return JsonResponse({'error': 'Error retrieving storage information'}, status=500)

