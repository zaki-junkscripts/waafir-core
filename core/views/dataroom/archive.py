"""
Archive operations views.
These views handle archiving and unarchiving documents, folders, and versions.
"""
from django.shortcuts import get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.core.exceptions import PermissionDenied
from django.utils import timezone
from django.views.decorators.http import require_POST
import json
import logging

from core.models import Document, DocumentVersion, DocumentAccess, Favorite
from core.models.user_business_profile import UserBusinessProfile
from core.permissions import can_modify_documents

logger = logging.getLogger(__name__)


@login_required(login_url='login')
def unarchive_item(request, document_id):
    """Unarchive a document or folder"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    document_item = get_object_or_404(Document, id=document_id)
    
    # Check permissions
    business_profile = document_item.dataroom.business_profile
    has_role_permission = can_modify_documents(request.user, business_profile)
    has_direct_permission = document_item.owner == request.user
    document_access = DocumentAccess.objects.filter(document=document_item, access_granted_user=request.user).first()
    has_edit_access = document_access and document_access.can_edit
    
    if not (has_role_permission or has_direct_permission or has_edit_access):
        raise PermissionDenied("You don't have permission to unarchive this item")
    
    try:
        # Get restore options from request
        restore_to_root = request.POST.get('restore_to_root', 'false').lower() == 'true'
        new_parent_id = request.POST.get('new_parent_id')
        
        # Check if original parent folder still exists and is not archived
        original_parent_exists = False
        if document_item.parent:
            original_parent_exists = not document_item.parent.archived
        
        # Determine where to restore the item
        new_parent = None
        restore_location = "original location"
        
        if restore_to_root:
            # Explicitly restore to root
            new_parent = None
            restore_location = "root folder"
        elif new_parent_id:
            # Restore to specified folder
            try:
                new_parent = Document.objects.get(
                    id=new_parent_id,
                    dataroom=document_item.dataroom,
                    is_folder=True,
                    archived=False
                )
                restore_location = f"folder '{new_parent.document_name}'"
            except Document.DoesNotExist:
                return JsonResponse({'error': 'Target folder not found or is archived'}, status=400)
        elif original_parent_exists:
            # Restore to original location (parent is not archived)
            new_parent = document_item.parent
            restore_location = f"original location (folder '{new_parent.document_name}')"
        else:
            # Parent is archived, restore to root
            new_parent = None
            restore_location = "root folder (original parent was archived)"
        
        # If it's a folder, unarchive all children recursively
        if document_item.is_folder:
            def unarchive_children(parent):
                children = Document.objects.filter(parent=parent)
                for child in children:
                    child.archived = False
                    # Keep the parent reference to maintain hierarchy
                    child.save(update_fields=['archived'])
                    if not child.is_folder:
                        for version in child.versions.all():
                            version.archived = False
                            version.save()
                    else:
                        unarchive_children(child)
            
            unarchive_children(document_item)
        
        # Update parent if necessary
        if new_parent != document_item.parent:
            document_item.parent = new_parent
        
        # Unarchive the item itself
        document_item.archived = False
        document_item.save()
        
        # If it's a document, also unarchive its versions if requested
        if not document_item.is_folder:
            unarchive_all_versions = request.POST.get('unarchive_all_versions', 'true').lower() == 'true'
            if unarchive_all_versions:
                for version in document_item.versions.all():
                    version.archived = False
                    version.save()
        
        return JsonResponse({
            'success': True,
            'restore_location': restore_location,
            'original_parent_exists': original_parent_exists
        })
        
    except Exception as e:
        logger.error(f"Error unarchiving document {document_id}: {str(e)}")
        return JsonResponse({'error': 'Failed to unarchive item'}, status=500)


@login_required(login_url='login')
def unarchive_version(request, version_id):
    """Unarchive a specific document version"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    try:
        version = get_object_or_404(DocumentVersion, id=version_id)
        document = version.document
        
        # Get business profile from dataroom
        business_profile = document.dataroom.business_profile
        
        # Check role-based permissions (Owners, Admins, Editors can modify)
        has_role_permission = can_modify_documents(request.user, business_profile)
        
        # Check direct document permissions
        has_direct_permission = document.owner == request.user
        
        # Get document access if it exists
        document_access = DocumentAccess.objects.filter(document=document, access_granted_user=request.user).first()
        has_edit_access = document_access and document_access.can_edit
        
        if not (has_role_permission or has_direct_permission or has_edit_access):
            return JsonResponse({
                'error': "You don't have permission to unarchive this version. Only Owners, Admins, and Editors can unarchive document versions."
            }, status=403)
        
        # Unarchive the version
        version.archived = False
        version.save()
        
        # If this is the latest version, also unarchive the document itself
        if document.latest_version_id == version.id and document.archived:
            document.archived = False
            document.save()
            
        return JsonResponse({
            'success': True,
            'id': str(version_id),
            'document_unarchived': not document.archived
        })
    except Exception as e:
        logger.error(f"Error unarchiving version {version_id}: {str(e)}")
        return JsonResponse({'error': str(e)}, status=500)


@require_POST
@login_required(login_url='login')
def bulk_archive(request):
    try:
        data = json.loads(request.body)
        document_ids = data.get('document_ids', [])
        
        # Get active business profile from session
        active_profile_id = request.session.get('active_business_profile_id')
        if not active_profile_id:
            return JsonResponse({'success': False, 'error': 'No active business profile'})
            
        user_business_profile = UserBusinessProfile.objects.select_related('business_profile').filter(
            id=active_profile_id,
            user=request.user
        ).first()
        
        if not user_business_profile:
            return JsonResponse({'success': False, 'error': 'Invalid business profile'})
        
        # Get documents that user has access to
        documents = Document.objects.filter(
            id__in=document_ids,
            dataroom__business_profile=user_business_profile.business_profile
        )
        
        # Archive documents and their versions
        for document in documents:
            document.archived = True
            document.archived_at = timezone.now()
            document.archived_by = request.user
            document.save()
            
            # Archive all versions of the document
            document.versions.all().update(archived=True)
            
            # Remove from favorites
            Favorite.objects.filter(document=document).delete()
        
        return JsonResponse({'success': True})
    except Exception as e:
        logger.error(f"Error in bulk_archive: {str(e)}")
        return JsonResponse({'success': False, 'error': str(e)})

