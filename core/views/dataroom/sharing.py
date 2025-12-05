"""
Document sharing and permissions views.
These views handle sharing documents with users and managing access permissions.
"""
from django.shortcuts import get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.core.exceptions import PermissionDenied
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.conf import settings
import json
import logging
import uuid

from core.models import Document, DocumentAccess, CustomUser
from core.permissions import can_modify_documents
from core.utils.url_utils import get_invitation_url

logger = logging.getLogger(__name__)


@login_required(login_url='login')
def share_document(request, document_id):
    """Share a document with other users"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    document = get_object_or_404(Document, id=document_id)
    
    # Get business profile from dataroom
    business_profile = document.dataroom.business_profile
    
    # Check role-based permissions (Owners, Admins, Editors can modify)
    has_role_permission = can_modify_documents(request.user, business_profile)
    
    # Check direct document permissions
    has_direct_permission = document.owner == request.user
    
    # Check if user has explicit share permission
    has_share_permission = DocumentAccess.objects.filter(
        document=document,
        access_granted_user=request.user,
        can_share=True
    ).exists()
    
    if not (has_role_permission or has_direct_permission or has_share_permission):
        raise PermissionDenied("You don't have permission to share this document. Only Owners, Admins, and Editors can share documents.")
    
    try:
        # Try to parse JSON data first
        if request.content_type == 'application/json':
            data = json.loads(request.body)
            user_emails = data.get('users', [])
            permissions = data.get('permissions', {})
        else:
            # Handle form data
            email = request.POST.get('email')
            user_emails = [email] if email else []
            permissions = {
                'can_view': True,  # Always grant view permission
                'can_edit': request.POST.get('can_edit') == 'true',
                'can_download': request.POST.get('can_download') == 'true',
                'can_share': request.POST.get('can_share') == 'true',
                'can_print': request.POST.get('can_print') == 'true'
            }
        
        # Validate permissions
        valid_permissions = {'can_view', 'can_edit', 'can_download', 'can_share', 'can_print'}
        if not all(perm in valid_permissions for perm in permissions.keys()):
            return JsonResponse({'error': 'Invalid permissions specified'}, status=400)
        
        # Get users and create access
        shared_with = []
        for email in user_emails:
            # Check if user already exists
            user = CustomUser.objects.filter(email=email).first()
            
            # Create or get the access permission
            access, created = DocumentAccess.objects.get_or_create(
                document=document,
                email=email,
                defaults={
                    'granted_by': request.user,
                    'access_granted_user': user,
                    'can_edit': permissions.get('can_edit', False),
                    'can_share': permissions.get('can_share', False),
                    'can_download': permissions.get('can_download', True),
                    'can_print': permissions.get('can_print', False),
                    'can_screenshot': permissions.get('can_screenshot', False),
                    'can_view': True,
                    'invitation_token': str(uuid.uuid4()) if not user else None,
                    'invitation_accepted': bool(user)
                }
            )
            
            if not created:
                # Update existing permissions
                for perm, value in permissions.items():
                    setattr(access, perm, value)
                access.save()
            
            # Add to shared_with list
            if user:
                shared_with.append({
                    'email': email,
                    'name': f"{user.first_name} {user.last_name}",
                    'permissions': permissions
                })
            else:
                shared_with.append({
                    'email': email,
                    'is_new_user': True,
                    'permissions': permissions
                })
            
            # Send email notification/invitation
            if user:
                # Send notification to existing user
                context = {
                    'document_name': document.document_name,
                    'shared_by': request.user.get_full_name() or request.user.email,
                    'login_url': f"{settings.FRONTEND_URL}/login"
                }
                
                email_body = render_to_string('emails/document_shared.html', context)
                
                send_mail(
                    subject=f'Document shared with you: {document.document_name}',
                    message=email_body,
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[email],
                    html_message=email_body
                )
            else:
                # Send invitation to new user
                invite_url = get_invitation_url(access.invitation_token)
                context = {
                    'document_name': document.document_name,
                    'shared_by': request.user.get_full_name() or request.user.email,
                    'company_name': request.user.user_business_profiles.select_related('business_profile').first().business_profile.company_name,
                    'invite_url': invite_url
                }
                
                email_body = render_to_string('emails/document_share_invitation.html', context)
                
                send_mail(
                    subject=f'Invitation to access shared document: {document.document_name}',
                    message=email_body,
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[email],
                    html_message=email_body
                )
        
        return JsonResponse({
            'message': 'Document shared successfully',
            'shared_with': shared_with
        })
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON data'}, status=400)
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=400)


@login_required(login_url='login')
def revoke_access(request, document_id, user_id):
    """Revoke a user's access to a document"""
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
        raise PermissionDenied("You don't have permission to revoke access. Only Owners, Admins, and Editors can manage document access.")
    
    access = get_object_or_404(DocumentAccess, 
                              document=document,
                              access_granted_user_id=user_id)
    access.delete()
    
    return JsonResponse({'message': 'Access revoked successfully'})


@login_required(login_url='login')
def update_access_permissions(request, document_id):
    """Update access permissions for a shared document"""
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
        raise PermissionDenied("You don't have permission to update access. Only Owners, Admins, and Editors can manage document access.")
    
    try:
        data = json.loads(request.body)
        user_id = data.get('user_id')
        permissions = data.get('permissions', {})
        
        access = get_object_or_404(DocumentAccess,
                                  document=document,
                                  access_granted_user_id=user_id)
        
        # Update permissions
        for perm, value in permissions.items():
            if hasattr(access, perm):
                setattr(access, perm, value)
        
        access.save()
        
        return JsonResponse({
            'message': 'Permissions updated successfully',
            'permissions': {
                'can_view': access.can_view,
                'can_edit': access.can_edit,
                'can_download': access.can_download
            }
        })
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON data'}, status=400)

