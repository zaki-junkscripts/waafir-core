from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpResponse, FileResponse, Http404
from django.db.models import Q, Exists, OuterRef, Case, When, Value, BooleanField, Subquery, Max, F, CharField
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from ..models import Dataroom, Document, DocumentVersion, DocumentAccess, CustomUser, Favorite
from ..utils.s3_utils import (
    upload_file_to_s3, 
    upload_dataroom_file_to_s3, 
    generate_presigned_url,
    upload_watermarked_pdf_to_s3,
    check_watermarked_pdf_exists_in_s3,
    get_watermarked_pdf_presigned_url,
    get_watermarked_pdf_content_from_s3
)
from ..utils.file_validators import FileValidators
from ..utils.validators import validate_and_sanitize_search_query
import json
import logging
from django.utils import timezone
import os
from django.conf import settings
from django.http import Http404
from django.core.cache import cache
from ..utils.watermark_utils import add_watermark_to_pdf, watermark_image
from ..utils.document_converter import convert_to_pdf
from django.core.mail import send_mail
from django.template.loader import render_to_string
import uuid
from ..permissions import can_modify_documents, can_view_dataroom_documents
from django.contrib import messages
from core.models.transaction.transaction_document import TransactionDocument
from core.models.transaction.transaction_access import TransactionAccess
from core.models.transaction.transaction import Transaction
from core.models.user_business_profile import UserBusinessProfile
from django.views.decorators.http import require_POST, require_GET
from core.utils.document_utils import get_mime_type_from_file, can_be_converted_to_pdf
from django.utils.timesince import timesince
from django.urls import reverse
from django.db import transaction
from pathlib import Path
from datetime import datetime, timedelta
from core.utils.url_utils import get_invitation_url
from django.contrib.contenttypes.models import ContentType
from auditlog.models import LogEntry
from core.utils.ip_utils import get_client_ip
from ..utils.excel_watermark_utils import process_excel_with_watermark
import requests
from core.utils.profile_utils import get_active_business_profile        
# Import from the dataroom package's helpers module
# Note: When this file is loaded, it's loaded as core.views.dataroom_views,
# so we need to import from the dataroom package explicitly
try:
    from core.views.dataroom.helpers import (
        get_document_transaction_links,
        ensure_dataroom_exists,
        get_breadcrumbs,
        get_breadcrumbs_by_folder,
        determine_content_type,
        generate_secure_document_url
    )
except ImportError:
    # Fallback for when loaded directly (shouldn't happen, but just in case)
    from .dataroom.helpers import (
        get_document_transaction_links,
        ensure_dataroom_exists,
        get_breadcrumbs,
        get_breadcrumbs_by_folder,
        determine_content_type,
        generate_secure_document_url
    )
                

logger = logging.getLogger(__name__)
        
# Import main views from the main_views module
# Note: When this file is loaded as core.views.dataroom_views, we need to use absolute import
try:
    from core.views.dataroom.main_views import (
        dataroom_view,
        folder_view,
        document_preview,
        favorites_view,
        archived_files_view,
        security_settings_view
    )
except ImportError:
    # Fallback for when loaded directly (shouldn't happen, but just in case)
    from .main_views import (
        dataroom_view,
        folder_view,
        document_preview,
        favorites_view,
        archived_files_view,
        security_settings_view
    )

@login_required(login_url='login')
@require_POST
def upload_document(request):
    """Upload new documents to the dataroom"""
    try:
        # Get user's business profile from session (same approach as in dataroom_view)
        active_profile_id = request.session.get('active_business_profile_id')
        if active_profile_id:
            user_business_profile = UserBusinessProfile.objects.select_related('business_profile').filter(
                id=active_profile_id,
                user=request.user
            ).first()
            
            if not user_business_profile:
                # Clear invalid session data
                if 'active_business_profile_id' in request.session:
                    del request.session['active_business_profile_id']
                # Fallback to first profile
                user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
        else:
            # Fallback to first profile if no active profile is set
            user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
        
        if not user_business_profile:
            logger.error(f"No business profile found for user {request.user.id}")
            return JsonResponse({'error': 'No business profile found'}, status=404)
        
        business_profile = user_business_profile.business_profile
        
        # Get or create dataroom for the business profile
        dataroom = ensure_dataroom_exists(business_profile)
        
        # Check if user has permission to upload documents
        if not can_modify_documents(request.user, business_profile):
            logger.warning(f"User {request.user.id} does not have permission to upload documents")
            return JsonResponse({'error': 'You do not have permission to upload documents'}, status=403)
        
        # Get the files - handle both single and multiple files
        if 'file' not in request.FILES:
            return JsonResponse({'error': 'No file provided'}, status=400)
        
        # Use getlist to handle multiple files with the same field name
        files = request.FILES.getlist('file')
        if not files:
            return JsonResponse({'error': 'No valid files provided'}, status=400)
            
        # Check if this is a folder upload with structure preservation
        preserve_structure = request.POST.get('preserve_structure', 'false').lower() == 'true'
        is_folder_upload = request.POST.get('is_folder_upload', 'false').lower() == 'true'
        top_level_folder_id = request.POST.get('top_level_folder_id')
        top_level_folder_name = request.POST.get('top_level_folder_name', '')
        
        # Get relative paths for folder structure
        relative_paths = request.POST.getlist('relative_paths')
        
        # Legacy support for old upload parameters
        parent_folder_id = request.POST.get('parent_folder_id') or top_level_folder_id
        current_path = request.POST.get('current_path', '/')
        
        # Find parent folder
        parent_folder = None
        document_path = current_path
        
        if parent_folder_id:
            # If parent_folder_id is provided, find the folder by ID
            try:
                parent_folder = Document.objects.get(id=parent_folder_id, is_folder=True)
                # Calculate the full path based on the folder's path
                document_path = parent_folder.document_path
                
                # Make sure the path ends with a slash
                if not document_path.endswith('/'):
                    document_path += '/'
                    
            except Document.DoesNotExist:
                logger.warning(f"[UPLOAD] Parent folder with ID {parent_folder_id} not found")
                return JsonResponse({'error': 'Parent folder not found'}, status=404)
        elif current_path != '/':
            # If no parent_folder_id but we have a non-root current_path, find the folder by path
            try:
                parent_folder = Document.objects.filter(
                    dataroom=dataroom,
                    document_path=current_path,
                    is_folder=True,
                    archived=False
                ).first()
                
                if parent_folder:
                    document_path = current_path
                else:
                    logger.warning(f"[UPLOAD] No folder found at path: {current_path}, defaulting to root folder")
            except Exception as e:
                logger.error(f"[UPLOAD] Error finding parent folder by path {current_path}: {str(e)}")
        else:
            logger.warning(f"[UPLOAD] Using root folder as no parent_folder_id or non-root path provided")

        # Helper function to create nested folder structure
        def create_nested_folders(relative_path, top_folder):
            """
            Create nested folder structure based on relative path.
            Returns the final folder where the file should be placed.
            """
            if not relative_path or '/' not in relative_path:
                return top_folder
            
            # Split the path and remove the filename
            path_parts = relative_path.split('/')[1:-1]  # Skip root folder name and filename
            current_folder = top_folder
            current_path = top_folder.document_path.rstrip('/')
            
            for folder_name in path_parts:
                if not folder_name:  # Skip empty parts
                    continue
                    
                # Build the expected path for this folder
                expected_path = f"{current_path}/{folder_name}/"
                
                # Check if folder already exists
                existing_folder = Document.objects.filter(
                    dataroom=dataroom,
                    parent=current_folder,
                    document_name=folder_name,
                    is_folder=True,
                    archived=False
                ).first()
                
                if existing_folder:
                    current_folder = existing_folder
                else:
                    # Calculate hierarchy values
                    parent_depth = current_folder.hierarchy_depth if current_folder else 0
                    new_depth = parent_depth + 1
                    
                    # Build hierarchy path
                    parent_hierarchy_path = current_folder.hierarchy_path if current_folder else ''
                    new_hierarchy_path = f"{parent_hierarchy_path}/{folder_name}" if parent_hierarchy_path else folder_name
                    
                    new_folder = Document.objects.create(
                        dataroom=dataroom,
                        document_name=folder_name,
                        document_path=expected_path,
                        is_folder=True,
                        owner=request.user,
                        parent=current_folder,
                        archived=False,
                        hierarchy_depth=new_depth,
                        hierarchy_path=new_hierarchy_path
                    )
                    current_folder = new_folder
                
                # Update current path for next iteration
                current_path = current_folder.document_path.rstrip('/')
            
            return current_folder

        # Process each file
        uploaded_files = []
        failed_files = []
        
        for file_index, file in enumerate(files):
            try:
                # Check if file size exceeds the dataroom's max_file_size
                try:
                    if file.size > dataroom.max_file_size:
                        error_msg = f'File {file.name} exceeds the maximum allowed size of {dataroom.max_file_size_formatted}'
                        failed_files.append({'name': file.name, 'error': error_msg})
                        continue
                except (AttributeError, TypeError) as e:
                    error_msg = f'Invalid file size for {file.name}'
                    failed_files.append({'name': file.name, 'error': error_msg})
                    continue
                
                # Determine the target folder for this file
                target_folder = parent_folder
                file_relative_path = None
                
                if preserve_structure and relative_paths and file_index < len(relative_paths):
                    file_relative_path = relative_paths[file_index]
                    
                    # Create nested folder structure if needed
                    if file_relative_path and '/' in file_relative_path:
                        target_folder = create_nested_folders(file_relative_path, parent_folder)
                    else:
                        logger.warning(f"[UPLOAD] No nested structure needed for {file.name}")
                
                # Calculate target document path
                if target_folder:
                    target_document_path = target_folder.document_path
                    if not target_document_path.endswith('/'):
                        target_document_path += '/'
                else:
                    target_document_path = '/'
                

                # Check if the upload would exceed the dataroom storage limit
                file_size = file.size
                current_storage = dataroom.used_storage
                storage_limit = dataroom.storage_limit
                
                # Check for existing document in the target folder
                existing_document = Document.objects.filter(
                    dataroom=dataroom,
                    document_name__iexact=file.name,  # Case-insensitive check
                    parent=target_folder,
                    is_folder=False
                ).first()
                    
                if existing_document and existing_document.size:
                    net_new_size = file_size - existing_document.size
                    if net_new_size < 0:
                        net_new_size = 0  # If new file is smaller, don't subtract
                else:
                    net_new_size = file_size
                    
                if current_storage + net_new_size > storage_limit:
                    logger.warning(f"[UPLOAD] Upload of {file.name} would exceed storage limit for dataroom {dataroom.id}")
                    # Format the sizes for human-readable error message
                    current_gb = current_storage / (1024 * 1024 * 1024)
                    limit_gb = storage_limit / (1024 * 1024 * 1024)
                    remaining_gb = (storage_limit - current_storage) / (1024 * 1024 * 1024)
                    error_msg = f'Upload of {file.name} would exceed your dataroom storage limit of {limit_gb:.2f} GB. You currently have {current_gb:.2f} GB used with only {remaining_gb:.2f} GB remaining.'
                    failed_files.append({'name': file.name, 'error': error_msg})
                    continue
                
                # Use the centralized utility to get the document type
                document_type = get_mime_type_from_file(file)
                
                # Log information about current upload for debugging
                target_name = target_folder.document_name if target_folder else "Root"
                
                # Upload file to S3 with the correct path
                success, result = upload_dataroom_file_to_s3(
                    file, 
                    business_profile.user_profile_type,
                    str(business_profile.id),
                    str(dataroom.id),
                    target_document_path  # Use the target document path
                )
                
                if not success:
                    logger.error(f"[UPLOAD] Failed to upload file {file.name} to S3: {result}")
                    failed_files.append({'name': file.name, 'error': f'Failed to upload file: {result}'})
                    continue
                
                # If an existing document is found in the target folder, create a new version
                if existing_document:
                    # Check if the document types match
                    if document_type != existing_document.document_type:
                        error_msg = f'New version of {file.name} must be the same file type as the original document'
                        failed_files.append({'name': file.name, 'error': error_msg})
                        continue
                    
                    # Check if user has permission to upload new versions
                    is_owner = existing_document.owner == request.user
                    has_direct_access = DocumentAccess.objects.filter(
                        document=existing_document,
                        access_granted_user=request.user,
                        can_edit=True
                    ).exists()
                    
                    has_role_permission = can_modify_documents(request.user, business_profile)
                    
                    if not (is_owner or has_direct_access or has_role_permission):
                        error_msg = f"You don't have permission to update {file.name}. Only Owners, Admins, and Editors can upload new versions."
                        failed_files.append({'name': file.name, 'error': error_msg})
                        continue
                    
                    # Get the next version number
                    latest_version = existing_document.versions.order_by('-version_number').first()
                    next_version_number = (latest_version.version_number + 1) if latest_version else 1
                    
                    # Create new version
                    version = DocumentVersion.objects.create(
                        document=existing_document,
                        uploaded_by=request.user,
                        document_path=result,  # S3 URL
                        change_description=request.POST.get('description', 'New version'),
                        version_number=next_version_number,
                        archived=False
                    )
                    
                    # Update document with latest version and unarchive if it was archived
                    existing_document.latest_version = version
                    if existing_document.archived:
                        existing_document.archived = False
                    existing_document.updated_at = timezone.now()
                    existing_document.save()
                    
                    uploaded_files.append({
                        'id': str(existing_document.id),
                        'name': existing_document.document_name,
                        'path': existing_document.document_path,
                        'type': existing_document.document_type,
                        'url': result,
                        'created_at': existing_document.created_at.isoformat(),
                        'updated_at': existing_document.updated_at.isoformat(),
                        'owner': f"{existing_document.owner.first_name} {existing_document.owner.last_name}",
                        'is_version': True,
                        'version_number': next_version_number,
                        'is_new_version': True,
                        'message': f'New version of {file.name} uploaded successfully'
                    })
                else:
                    # Calculate hierarchy values for the document
                    parent_depth = target_folder.hierarchy_depth if target_folder else 0
                    document_depth = parent_depth + 1
                    
                    # Build hierarchy path for the document
                    parent_hierarchy_path = target_folder.hierarchy_path if target_folder else ''
                    document_hierarchy_path = f"{parent_hierarchy_path}/{file.name}" if parent_hierarchy_path else file.name
                    
                    # Create new document record with the correct path
                    document = Document.objects.create(
                        dataroom=dataroom,
                        document_name=file.name,
                        document_path=target_document_path,  # Use the target document path
                        document_type=document_type,
                        size=file.size,  # Add file size here
                        owner=request.user,
                        parent=target_folder,  # Set the target folder as parent
                        is_folder=False,
                        archived=False,
                        hierarchy_depth=document_depth,
                        hierarchy_path=document_hierarchy_path
                    )
                    
                    # Create initial version
                    initial_version = DocumentVersion.objects.create(
                        document=document,
                        uploaded_by=request.user,
                        document_path=result,  # S3 URL
                        change_description='Initial upload',
                        version_number=1,
                        archived=False
                    )
                    
                    # Set the latest version
                    document.latest_version = initial_version
                    document.save()
                    
                    uploaded_files.append({
                        'id': str(document.id),
                        'name': document.document_name,
                        'path': document.document_path,
                        'type': document.document_type,
                        'url': result,
                        'created_at': document.created_at.isoformat(),
                        'updated_at': document.updated_at.isoformat(),
                        'owner': f"{document.owner.first_name} {document.owner.last_name}",
                        'is_version': False,
                        'is_new_version': False,
                        'message': f'{file.name} uploaded successfully to {target_name}'
                    })
                    
            except Exception as e:
                logger.error(f"[UPLOAD] Error processing file {file.name}: {str(e)}")
                failed_files.append({'name': file.name, 'error': f'Error processing file: {str(e)}'})
                continue
        
        # Prepare response
        response_data = {
            'success': len(uploaded_files) > 0,
            'uploaded_count': len(uploaded_files),
            'failed_count': len(failed_files),
            'uploaded_files': uploaded_files,
            'failed_files': failed_files
        }
        
        # Build detailed message with failed file names, one per line
        if len(uploaded_files) > 0 and len(failed_files) == 0:
            # All files uploaded successfully
            response_data['message'] = f'All {len(uploaded_files)} files uploaded successfully'

        elif len(uploaded_files) > 0 and len(failed_files) > 0:
            # Some files uploaded, some failed
            failed_names = [file['name'].strip() for file in failed_files]
            failed_names_html = '<br>'.join(failed_names[:5])  # For frontend

            if len(failed_files) > 5:
                failed_names_html += f'<br>... and {len(failed_files) - 5} more files'

            response_data['message'] = (
                f'{len(uploaded_files)} file{"s" if len(uploaded_files) > 1 else ""} uploaded successfully.<br><br>'
                f'Failed files:<br>{failed_names_html}'
            )

        else:
            # All files failed
            failed_names = [file['name'].strip() for file in failed_files]
            failed_names_html = '<br>'.join(failed_names[:10])

            if len(failed_files) > 10:
                failed_names_html += f'<br>... and {len(failed_files) - 10} more files'

            response_data['message'] = (
                f'All {len(failed_files)} {"file" if len(failed_files) == 1 else "files"} failed to upload:<br>{failed_names_html}'
            )

            return JsonResponse(response_data, status=400)

        
        return JsonResponse(response_data)
        
    except Exception as e:
        logger.error(f"[UPLOAD] Unexpected error in upload_document: {str(e)}")
        return JsonResponse({'error': f'Upload failed: {str(e)}'}, status=500)

@login_required(login_url='login')
def upload_new_version(request, document_id):
    """Upload a new version of an existing document"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    if 'file' not in request.FILES:
        return JsonResponse({'error': 'No file provided'}, status=400)
    
    document = get_object_or_404(Document, id=document_id)
    dataroom = document.dataroom
    file = request.FILES['file']
    
    # Check if file size exceeds the dataroom's max_file_size
    if file.size > dataroom.max_file_size:
        return JsonResponse({
            'error': f'File size exceeds the maximum allowed size of {dataroom.max_file_size_formatted}'
        }, status=400)
    
    # Get business profile from dataroom
    business_profile = document.dataroom.business_profile
    
    # Check if user has permission to upload (Owners, Admins, Editors)
    is_owner = document.owner == request.user
    has_direct_access = DocumentAccess.objects.filter(
        document=document,
        access_granted_user=request.user,
        can_edit=True
    ).exists()
    
    from ..permissions import can_modify_documents
    has_role_permission = can_modify_documents(request.user, business_profile)
    
    if not (is_owner or has_direct_access or has_role_permission):
        raise PermissionDenied("You don't have permission to upload new versions. Only Owners, Admins, and Editors can upload new versions.")
    
    # Use the centralized utility to get the document type
    document_type = get_mime_type_from_file(file)
    
    # Validate file type and name
    if document_type != document.document_type:
        return JsonResponse({'error': 'New version must be the same file type as the original document'}, status=400)
    
    if file.name != document.document_name:
        return JsonResponse({'error': 'New version must have the same filename as the original document'}, status=400)
    
    # Check if the upload would exceed the dataroom storage limit
    file_size = file.size
    dataroom = document.dataroom
    current_storage = dataroom.used_storage
    storage_limit = dataroom.storage_limit
    
    # Calculate the net new size (difference between new and old version)
    current_size = document.size or 0
    net_new_size = file_size - current_size
    if net_new_size < 0:
        net_new_size = 0  # If new file is smaller, don't subtract
        
    if current_storage + net_new_size > storage_limit:
        logger.warning(f"Upload would exceed storage limit for dataroom {dataroom.id}: {current_storage + net_new_size} > {storage_limit}")
        # Format the sizes for human-readable error message
        current_gb = current_storage / (1024 * 1024 * 1024)
        limit_gb = storage_limit / (1024 * 1024 * 1024)
        remaining_gb = (storage_limit - current_storage) / (1024 * 1024 * 1024)
        return JsonResponse({
            'error': f'This upload would exceed your dataroom storage limit of {limit_gb:.2f} GB. You currently have {current_gb:.2f} GB used with only {remaining_gb:.2f} GB remaining. Please free up space or contact your administrator to increase the limit.'
        }, status=400)
    
    # Validate file
    # try:
    #     validator = FileValidators.get_validator_for_field('document')
    #     if validator:
    #         validator(file)
    # except Exception as e:
    #     return JsonResponse({'error': str(e)}, status=400)
    
    # Upload file to S3 with new folder structure
    business_profile = document.dataroom.business_profile
    success, result = upload_dataroom_file_to_s3(
        file,
        business_profile.user_profile_type,
        str(business_profile.id),
        str(document.dataroom.id),
        document.document_path
    )
    
    if not success:
        return JsonResponse({'error': f'Failed to upload file: {result}'}, status=500)
    
    # Get the next version number
    latest_version = document.versions.order_by('-version_number').first()
    next_version_number = (latest_version.version_number + 1) if latest_version else 1
    
    # Create new version
    version = DocumentVersion.objects.create(
        document=document,
        uploaded_by=request.user,
        document_path=result,  # S3 URL
        change_description=request.POST.get('description', ''),
        version_number=next_version_number,
        archived=False  # Ensure new version is not archived, even if document is
    )
    
    # Update document with latest version and unarchive if it was archived
    document.latest_version = version
    
    # If document was archived, unarchive it when a new version is uploaded
    if document.archived:
        document.archived = False
        
    document.save()
    
    # Check if document is linked to any transactions
    from core.models.transaction.transaction_document import TransactionDocument
    transaction_documents = TransactionDocument.objects.filter(document=document)
    
    # If document is linked to transactions and this is a normal POST request
    # Return transaction info so the frontend can ask user how to update
    if transaction_documents.exists() and not request.POST.get('update_transactions'):
        # Use the get_document_transaction_links function to get transaction links
        transactions = get_document_transaction_links(document, str(document.id))
        
        return JsonResponse({
            'document_id': str(document.id),
            'version': version.version_number,
            'uploaded_by': f"{version.uploaded_by.first_name} {version.uploaded_by.last_name}",
            'upload_timestamp': version.upload_timestamp.isoformat(),
            'description': version.change_description,
            'has_transactions': True,
            'transactions': transactions
        })
    
    # If update_transactions parameter is provided, handle transaction updates
    if request.POST.get('update_transactions'):
        update_type = request.POST.get('update_type', 'none')

        if update_type == 'all':
            # Update version in all linked transactions
            try:
                updated_count = transaction_documents.update(version=version.version_number)
            except Exception as e:
                logger.error(f"Error updating all transaction documents: {str(e)}")
        elif update_type == 'selected':
            # Update only selected transactions
            selected_transaction_ids = request.POST.getlist('selected_transactions[]')
            
            if selected_transaction_ids:
                try:
                    updated_count = transaction_documents.filter(
                        transaction_id__in=selected_transaction_ids
                    ).update(version=version.version_number)
                except Exception as e:
                    logger.error(f"Error updating selected transaction documents: {str(e)}")
            else:
                logger.warning("Selected transactions update requested but no transaction IDs were provided")
        else:
            logger.warning(f"Unknown update_type: {update_type}, no transaction documents were updated")
    # If no explicit update_transactions parameter, but we're not asking for confirmation,
    # auto-update all transaction documents to use the latest version for consistency
    elif not transaction_documents.exists():
        # No transactions linked, nothing to update
        logger.info(f"No transactions linked to document {document.id}, nothing to update")
    else:
        # Auto-update all transaction documents to the latest version
        try:
            updated_count = transaction_documents.update(version=version.version_number)
        except Exception as e:
            logger.error(f"Error auto-updating transaction documents: {str(e)}")
    
    return JsonResponse({
        'version': version.version_number,
        'uploaded_by': f"{version.uploaded_by.first_name} {version.uploaded_by.last_name}",
        'upload_timestamp': version.upload_timestamp.isoformat(),
        'description': version.change_description,
        'has_transactions': False
    })

@login_required(login_url='login')
def get_versions(request, document_id):
    """Get version history for a document"""
    document = get_object_or_404(Document, id=document_id)
    
    # Check if user has access to view versions
    is_owner = document.owner == request.user
    has_direct_access = DocumentAccess.objects.filter(
        document=document,
        access_granted_user=request.user,
        can_view=True
    ).exists()
    
    # Get business profile from dataroom
    business_profile = document.dataroom.business_profile
    
    # Check if user has permission to view this document based on role
    from ..permissions import can_view_dataroom_documents
    has_role_permission = can_view_dataroom_documents(request.user, business_profile)
    
    if not (is_owner or has_direct_access or has_role_permission):
        raise PermissionDenied("You don't have permission to view versions of this document. Only document owners and users with view access can see version history.")
    
    # Get all versions, including archived ones
    versions = document.versions.all().order_by('-version_number')
    versions_data = []
    
    for version in versions:
        # Safely get size - some older versions might not have this attribute
        try:
            size = version.size if hasattr(version, 'size') else None
        except AttributeError:
            # If size isn't available, try to estimate from document if it's the latest version
            size = document.size if version.id == document.latest_version_id else 0
        
        version_data = {
            'id': str(version.id),
            'version_number': version.version_number,
            'uploaded_by': str(version.uploaded_by.id),
            'uploaded_by_name': version.uploaded_by.get_full_name(),
            'upload_timestamp': version.upload_timestamp.isoformat(),
            'description': version.change_description,
            'archived': version.archived,
            'size': size,
            'is_current': document.latest_version_id == version.id
        }
        versions_data.append(version_data)
    
    return JsonResponse({
        'versions': versions_data,
        'document_name': document.document_name,
        'document_archived': document.archived
    })

@login_required(login_url='login')
def download_document(request, document_id, version=None):
    """Download a specific version of a document. If version is not specified, downloads the latest version."""
    try:
        document = get_object_or_404(Document, id=document_id)
        
        # Check if user has access to download
        has_direct_access = document.owner == request.user or DocumentAccess.objects.filter(
            document=document,
            access_granted_user=request.user,
            can_download=True
        ).exists()
        
        user_business_profile = get_active_business_profile(request)
        if not user_business_profile:
            logger.error(f"No business profile found for user {request.user.id}")
            messages.error(request, 'No business profile found for your account.')
            
            return redirect('home')
            
        is_investor = user_business_profile.business_profile.is_investor()
            
            # Validate access based on user type
        if is_investor:
            # Investors MUST have both transaction_id and version parameters
            if not version:
                logger.warning(f"Investor user {request.user.id} attempted to access document {document_id} without required parameters: version={version}")
                messages.error(request, 'Access denied. Investors must access documents through transactions with specific versions.')
                
                return redirect('home')
                
            # Validate that the transaction-version combination is valid for this document
            transaction_links = get_document_transaction_links(document, document_id)
            valid_access = False
            for link in transaction_links:
                if (str(link['version']) == str(version)):
                    valid_access = True
                    break
                                
                if not valid_access:
                    logger.warning(f"Invalid transaction-version combination for investor user {request.user.id}: version={version} not found in transaction_links")
                    messages.error(request, f'Invalid access parameters: version {version} not found for this document.')
                    return redirect('home')
        
        LogEntry.objects.create(
                actor=request.user,
                action=3,  # Access action
                content_type=ContentType.objects.get_for_model(Document),
                object_id=None,  # Convert UUID to string
                object_repr=f"Downloaded document: {document.document_name}",
                changes={
                    'access_type': 'direct' if has_direct_access else 'business'
                }
            )
        
        # Check if user has access through a transaction
        has_transaction_access = False
        from core.models.transaction.transaction_document import TransactionDocument
        from core.models.transaction.transaction_access import TransactionAccess
        
        # Get all transactions this document is part of
        transactions = TransactionDocument.objects.filter(document=document).values_list('transaction_id', flat=True)
        
        # Check if user has access to any of these transactions
        if transactions:
            # Check if user is the transaction owner
            from core.models.transaction.transaction import Transaction
            transaction_owner_access = Transaction.objects.filter(
                id__in=transactions,
                owner=request.user
            ).exists()
            
            # Check if user has explicit download permission through TransactionAccess
            transaction_explicit_access = False
            # Get the user's business profile for transaction access check
            user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
            
            if user_business_profile and user_business_profile.business_profile:
                transaction_explicit_access = TransactionAccess.objects.filter(
                    transaction_id__in=transactions,
                    investor=user_business_profile.business_profile,
                    can_download=True,
                    invitation_accepted=True
                ).exists()
            
            has_transaction_access = transaction_owner_access or transaction_explicit_access
        
        if not (has_direct_access or has_transaction_access):
            raise PermissionDenied("You don't have permission to download this document")
        
        # Get the appropriate version
        if version is not None:
            document_version = document.versions.filter(version_number=version).first()
            if not document_version:
                return JsonResponse({'error': f'Version {version} not found'}, status=404)
        else:
            document_version = document.latest_version
            if not document_version:
                return JsonResponse({'error': 'No version available'}, status=404)
        
        # Generate pre-signed URL for download
        s3_expiration = getattr(settings, 'S3_PRESIGNED_URL_EXPIRATION', 3600)  # Default 1 hour
        success, result = generate_presigned_url(
            document_version.document_path,
            expiration=s3_expiration,
            file_name=document.document_name,
            content_disposition='attachment'  # Force download instead of display
        )
                
        view_as_pdf = can_be_converted_to_pdf(document.document_type)
        if success:          
            if document.document_type == 'application/xlsx':
                response = requests.get(result)
            
                if response.status_code != 200:
                    logger.error(f"Failed to fetch file from S3: {response.status_code}")
                    return HttpResponse('Failed to fetch file from storage', status=500)
                
                user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
                if not user_business_profile:
                    logger.error(f"No business profile found for user {request.user.id}")
                    return HttpResponse('User business profile not found', status=500)
                    
                user_info = {
                    'name': f"{document.owner.first_name} {document.owner.last_name}",
                    'email': document.owner.email,
                    'company': user_business_profile.business_profile.company_name if user_business_profile else '',
                    'access_time': timezone.now().strftime('%Y-%m-%d %H:%M:%S'),
                    'ip': get_client_ip(request)
                }
                # Check if this is an Excel file and apply watermarking
                file_content = response.content
                watermarked_content = process_excel_with_watermark(file_content, user_info)
                watermarked_url = None
                watermark_success = True
                watermark_error = None
            elif view_as_pdf:
                        
                watermarked_content, watermarked_url, watermark_success, watermark_error = process_document_for_watermarking(document, document_version, request)        
                if not watermark_success:
                    logger.error(f"Failed to process document {document_id} for watermarking: {watermark_error}")
                    raise Exception(f"Failed to process document for watermarking: {watermark_error}")

        if not success:
            logger.error(f"Failed to generate download URL for document {document.id}: {result}")
            return JsonResponse({'error': 'Failed to generate download URL'}, status=500)
        
        # Check if this is an AJAX request
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            # Return JSON for AJAX requests
            return JsonResponse({
                'download_url': watermarked_url,
                'filename': document.document_name
            })
        else:
            # For direct requests, return the watermarked content
            try:
                filename = f"{document.document_name}"
                content_type = determine_content_type(document)
                if view_as_pdf:
                    if document.document_type == 'application/pdf':
                        content_type = document.document_type
                    elif document.document_type.startswith('image/'):
                        content_type = document.document_type
                    else:
                        content_type = 'application/pdf'
                        filename = f"{filename}.pdf"
                    response = HttpResponse(watermarked_content, content_type=content_type)
                    response['Content-Disposition'] = f'attachment; filename="{filename}"'
                    return response
                elif document.document_type == 'application/xlsx':
                    response = HttpResponse(watermarked_content, content_type=content_type)
                    response['Content-Disposition'] = f'attachment; filename="{filename}"'
                    return response
                else:
                    return redirect(result)
            except Exception as e:
                logger.error(f"Error in direct download for document {document.id}: {str(e)}")
                return JsonResponse({'error': f'Error processing document for download: {str(e)}'}, status=500)
    
    except Exception as e:
        logger.exception(f"Unexpected error in download_document for document {document_id}: {str(e)}")
        messages.error(request, 'An error occurred while downloading the document. Please try again or contact support.')
        return redirect('home')

@login_required(login_url='login')
def download_version(request, version_id):
    """Download a specific version of a document"""
    version = get_object_or_404(DocumentVersion, id=version_id)
    document = version.document
    
    # Check if user has access to download
    if document.owner != request.user and not DocumentAccess.objects.filter(
        document=document,
        access_granted_user=request.user,
        can_download=True
    ).exists():
        raise PermissionDenied("You don't have permission to download this document")
    
    # Get original file extension
    original_name = document.document_name
    file_extension = original_name.split('.')[-1] if '.' in original_name else ''
    
    # Create version-specific filename while preserving extension
    if file_extension:
        base_name = original_name[:-(len(file_extension) + 1)]  # Remove extension and dot
        version_filename = f"{base_name} (v{version.version_number}).{file_extension}"
    else:
        version_filename = f"{original_name} (v{version.version_number})"
    
    # Generate pre-signed URL for download
    s3_expiration = getattr(settings, 'S3_PRESIGNED_URL_EXPIRATION', 3600)  # Default 1 hour
    success, result = generate_presigned_url(
        version.document_path,
        expiration=s3_expiration,
        file_name=version_filename,
        content_disposition='attachment',  # Force download instead of display
    )
    
    if not success:
        logger.error(f"Failed to generate download URL for version {version.id}: {result}")
        return JsonResponse({'error': 'Failed to generate download URL'}, status=500)
    
    # Check if document type supports watermarking
    view_as_pdf = can_be_converted_to_pdf(document.document_type)
    
    # Handle Excel files with watermarking
    if document.document_type == 'application/xlsx':
        try:
            # Download file content from S3
            response = requests.get(result)
            if response.status_code != 200:
                logger.error(f"Failed to fetch file from S3: {response.status_code}")
                return JsonResponse({'error': 'Failed to fetch file from storage'}, status=500)
            
            # Get user business profile for watermarking info
            user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
            if not user_business_profile:
                logger.error(f"No business profile found for user {request.user.id}")
                return JsonResponse({'error': 'User business profile not found'}, status=500)
                
            user_info = {
                'name': f"{request.user.first_name} {request.user.last_name}",
                'email': request.user.email,
                'company': user_business_profile.business_profile.company_name if user_business_profile else '',
                'access_time': timezone.now().strftime('%Y-%m-%d %H:%M:%S'),
                'ip': get_client_ip(request)
            }
            
            # Apply Excel watermarking
            file_content = response.content
            watermarked_content = process_excel_with_watermark(file_content, user_info)
            
            # Check if this is an AJAX request
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                # For AJAX requests, we need to create a temporary URL or return the content directly
                # Since we can't easily create a temporary URL, we'll return an error asking for direct download
                return JsonResponse({'error': 'Excel downloads must be requested directly, not via AJAX'}, status=400)
            else:
                # For direct requests, return the watermarked content
                response = HttpResponse(watermarked_content, content_type=document.document_type)
                response['Content-Disposition'] = f'attachment; filename="{version_filename}"'
                return response
                
        except Exception as e:
            logger.error(f"Error in Excel watermarked download for version {version_id}: {str(e)}")
            return JsonResponse({'error': f'Error processing Excel file for download: {str(e)}'}, status=500)
    
    elif view_as_pdf:
        # Use watermarking for supported document types (PDF, DOCX, TXT, images)
        try:
            # Generate a unique cache key for this version download
            cache_key = f'watermarked_download_{document.id}_v{version.version_number}'
            
            # Process document for watermarking
            watermarked_content, watermarked_url, watermark_success, watermark_error = process_document_for_watermarking(
                document, version, request, cache_key
            )
            
            if not watermark_success:
                logger.error(f"Failed to process version {version_id} for watermarked download: {watermark_error}")
                return JsonResponse({'error': f'Failed to process document for download: {watermark_error}'}, status=500)
            
            # Check if this is an AJAX request
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                # Return JSON for AJAX requests
                return JsonResponse({
                    'download_url': watermarked_url,
                    'filename': version_filename
                })
            else:
                # For direct requests, return the watermarked content
                # Determine the correct content type
                if document.document_type == 'application/pdf':
                    content_type = 'application/pdf'
                elif document.document_type.startswith('image/'):
                    content_type = document.document_type
                else:
                    # For converted documents (DOCX, TXT, etc.), they become PDF
                    content_type = 'application/pdf'
                    # Update filename to reflect PDF conversion
                    if not version_filename.lower().endswith('.pdf'):
                        version_filename = f"{version_filename}.pdf"
                
                response = HttpResponse(watermarked_content, content_type=content_type)
                response['Content-Disposition'] = f'attachment; filename="{version_filename}"'
                return response
                
        except Exception as e:
            logger.error(f"Error in watermarked download for version {version_id}: {str(e)}")
            return JsonResponse({'error': f'Error processing document for download: {str(e)}'}, status=500)
    else:
        # For unsupported document types, use regular download
        # Check if this is an AJAX request
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            # Return JSON for AJAX requests
            return JsonResponse({
                'download_url': result,
                'filename': version_filename
            })
        else:
            # Redirect to the pre-signed URL directly
            return redirect(result)

@login_required(login_url='login')
def delete_item(request, document_id):
    """Archive a document or folder instead of deleting it"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    document_item = get_object_or_404(Document, id=document_id)
    
    # Get business profile from dataroom
    business_profile = document_item.dataroom.business_profile
    
    # Check role-based permissions (Owners, Admins, Editors can modify)
    has_role_permission = can_modify_documents(request.user, business_profile)
    
    # Check direct document permissions
    has_direct_permission = document_item.owner == request.user
    
    # Get document access if it exists
    document_access = DocumentAccess.objects.filter(document=document_item, access_granted_user=request.user).first()
    has_edit_access = document_access and document_access.can_edit
    
    if not (has_role_permission or has_direct_permission or has_edit_access):
        raise PermissionDenied("You don't have permission to archive this item. Only Owners, Admins, and Editors can archive documents and folders.")
    
    try:
        # Archive the item
        document_item.archived = True
        document_item.save()
        
        # If it's a folder, archive all children recursively
        if document_item.is_folder:
            def archive_children(parent):
                children = Document.objects.filter(parent=parent)
                for child in children:
                    child.archived = True
                    # Keep the parent reference to maintain hierarchy
                    child.save(update_fields=['archived'])
                    if not child.is_folder:
                        for version in child.versions.all():
                            version.archived = True
                            version.save()
                    else:
                        archive_children(child)
            
            archive_children(document_item)
        
        # If it's a document, also archive all its versions
        if not document_item.is_folder:
            for version in document_item.versions.all():
                version.archived = True
                version.save()
        
        # Remove document from favorites when archived
        Favorite.objects.filter(document=document_item).delete()
        
        return JsonResponse({
            'success': True,
            'id': str(document_id)
        })
        
    except Exception as e:
        logger.error(f"Error archiving document {document_id}: {str(e)}")
        return JsonResponse({'error': f"An error occurred while archiving: {str(e)}"}, status=500)

# Import sharing views from the sharing module
try:
    from core.views.dataroom.sharing import (
        share_document,
        revoke_access,
        update_access_permissions
    )
except ImportError:
    # Fallback for when loaded directly (shouldn't happen, but just in case)
    from .sharing import (
        share_document,
        revoke_access,
        update_access_permissions
    )

# Import search views from the search module
try:
    from core.views.dataroom.search import (
        search_documents,
        search_archived_documents
    )
except ImportError:
    # Fallback for when loaded directly (shouldn't happen, but just in case)
    from .search import (
        search_documents,
        search_archived_documents
    )

@login_required(login_url='login')
def move_document(request, document_id):
    """Move a document to a different folder"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    document = get_object_or_404(Document, id=document_id)
    
    # Get business profile from dataroom
    business_profile = document.dataroom.business_profile
    
    # Check role-based permissions (Owners, Admins, Editors can modify)
    has_role_permission = can_modify_documents(request.user, business_profile)
    
    # Check direct document permissions
    has_direct_permission = (document.owner == request.user or DocumentAccess.objects.filter(
        document=document,
        access_granted_user=request.user,
        can_edit=True
    ).exists())
    
    if not (has_role_permission or has_direct_permission):
        raise PermissionDenied("You don't have permission to move this document. Only Owners, Admins, and Editors can move documents.")
    
    try:
        data = json.loads(request.body)
        new_path = data.get('new_path', '/')
        
        # Update document path
        document.document_path = f"{new_path.rstrip('/')}/{document.document_name}"
        if document.document_path.startswith('//'):
            document.document_path = document.document_path[1:]
        
        document.save()
        
        return JsonResponse({
            'id': str(document.id),
            'name': document.document_name,
            'path': document.document_path
        })
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON data'}, status=400)

@login_required(login_url='login')
def move_folder(request, folder_id):
    """Move a folder and its contents to a different location"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    folder = get_object_or_404(Document, id=folder_id, is_folder=True)
    
    # Get business profile from dataroom
    business_profile = folder.dataroom.business_profile
    
    # Check role-based permissions (Owners, Admins, Editors can modify)
    has_role_permission = can_modify_documents(request.user, business_profile)
    
    # Check direct document permissions
    has_direct_permission = folder.owner == request.user
    
    if not (has_role_permission or has_direct_permission):
        raise PermissionDenied("You don't have permission to move this folder. Only Owners, Admins, and Editors can move folders.")
    
    try:
        data = json.loads(request.body)
        new_path = data.get('new_path', '/')
        
        old_path = folder.document_path
        # Update folder path
        folder.document_path = f"{new_path.rstrip('/')}/{folder.document_name}"
        if folder.document_path.startswith('//'):
            folder.document_path = folder.document_path[1:]
        
        folder.save()
        
        # Update paths of all contained items
        contained_items = Document.objects.filter(
            dataroom=folder.dataroom,
            document_path__startswith=f"{old_path}/"
        )
        
        for item in contained_items:
            item.document_path = item.document_path.replace(old_path, folder.document_path, 1)
            item.save()
        
        return JsonResponse({
            'id': str(folder.id),
            'name': folder.document_name,
            'path': folder.document_path
        })
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON data'}, status=400)

@login_required(login_url='login')
def rename_item(request, document_id):
    """Rename a document or folder"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    item = get_object_or_404(Document, id=document_id)
    
    # Check if user has permission to rename:
    # 1. User must have modify permissions (Owner, Admin, Editor) OR
    # 2. Have explicit edit permission on this document
    
    # Get business profile from dataroom
    business_profile = item.dataroom.business_profile
    
    # Check role-based permissions (Owners, Admins, Editors can modify)
    has_role_permission = can_modify_documents(request.user, business_profile)
    
    # Check direct document permissions
    has_direct_permission = (item.owner == request.user or DocumentAccess.objects.filter(
        document=item,
        access_granted_user=request.user,
        can_edit=True
    ).exists())
    
    if not (has_role_permission or has_direct_permission):
        return JsonResponse({
            'error': "You don't have permission to rename this item. Only Owners, Admins, and Editors can rename documents."
        }, status=403)
    
    try:
        data = json.loads(request.body)
        new_name = data.get('new_name', '').strip()
        
        if not new_name:
            return JsonResponse({'error': 'Please enter a valid name'}, status=400)
        
        # Check if a file/folder with the same name exists in the same folder
        parent = item.parent
        
        # Query for items with the same name in the same parent folder
        duplicate_check = Document.objects.filter(
            dataroom=item.dataroom,
            parent=parent,  # Items in the same parent folder
            document_name__iexact=new_name,  # Case-insensitive name check
            archived=False  # Not archived
        ).exclude(id=item.id)  # Exclude the current item
        
        if duplicate_check.exists():
            existing_item = duplicate_check.first()
            return JsonResponse({
                'error': f'Cannot rename: An item named "{new_name}" already exists in this folder (found existing item: "{existing_item.document_name}").'
            }, status=400)
        
        # Update item name and path
        old_name = item.document_name
        old_path = item.document_path
        item.document_name = new_name
        
        # Update the document path
        if parent:
            item.document_path = f"{parent.document_path}/{new_name}"
        else:
            item.document_path = f"/{new_name}"
        
        # If it's a folder, update paths of contained items
        if item.is_folder:
            contained_items = Document.objects.filter(
                dataroom=item.dataroom,
                document_path__startswith=f"{old_path}/"
            )
            for contained_item in contained_items:
                contained_item.document_path = contained_item.document_path.replace(
                    f"{old_path}/",
                    f"{item.document_path}/",
                    1
                )
                contained_item.save()
        
        item.save()
        
        return JsonResponse({
            'id': str(item.id),
            'name': item.document_name,
            'path': item.document_path
        })
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid request format'}, status=400)
    except Exception as e:
        logger.error(f"Error renaming item {document_id}: {str(e)}", exc_info=True)
        return JsonResponse({'error': 'An error occurred while renaming the item'}, status=500)

# Import dataroom settings views from the dataroom_settings module
try:
    from core.views.dataroom.dataroom_settings import (
        toggle_encryption,
        toggle_watermark,
        check_print_permission,
        get_storage_info
    )
except ImportError:
    # Fallback for when loaded directly (shouldn't happen, but just in case)
    from .dataroom_settings import (
        toggle_encryption,
        toggle_watermark,
        check_print_permission,
        get_storage_info
    )

# Import favorites views from the favorites module
try:
    from core.views.dataroom.favorites import (
        toggle_favorite,
        get_favorites,
        bulk_toggle_favorite
    )
except ImportError:
    # Fallback for when loaded directly (shouldn't happen, but just in case)
    from .favorites import (
        toggle_favorite,
        get_favorites,
        bulk_toggle_favorite
    )

@login_required(login_url='login')
def get_document_details(request, document_id):
    """Get document details and preview URL"""
    document = get_object_or_404(Document, id=document_id)
    
    try:
        
        # Get URL parameters
        transaction_id = request.GET.get('from_transaction')
        version_from_url = request.GET.get('version')
                    
        has_direct_access = document.owner == request.user or DocumentAccess.objects.filter(
            document=document,
            access_granted_user=request.user,
            can_view=True
        ).exists()
        
        # Check if user has access through business profile membership
        has_business_access = can_view_dataroom_documents(request.user, document.dataroom.business_profile)
        
        # Check access through transaction
        has_transaction_access = False
        
        # Check transaction-based access
        if transaction_id:
            try:
                from core.models import Transaction, TransactionAccess
                # Check for transaction permission
                transaction = Transaction.objects.get(id=transaction_id)
                if (transaction.owner == request.user or 
                    TransactionAccess.objects.filter(
                        transaction=transaction,
                        investor__owner=request.user,
                        invitation_accepted=True,
                        can_view=True
                    ).exists()):
                    has_transaction_access = True
            except Transaction.DoesNotExist:
                logger.warning(f"Transaction {transaction_id} not found")
                raise PermissionDenied(f"Transaction {transaction_id} not found")
        
        # Also check from request attribute (for backward compatibility)
        specific_transaction_document = getattr(request, 'transaction_document', None)
        if specific_transaction_document:
            has_transaction_access = True
        # If no specific transaction found, check all transactions containing this document
        if not has_transaction_access:
            from core.models import TransactionDocument, Transaction
            # Get all transactions this document is part of
            transactions = TransactionDocument.objects.filter(document=document).values_list('transaction_id', flat=True)
            
            if transactions.exists():
                # Check if user is transaction owner
                transaction_owner_access = Transaction.objects.filter(
                    id__in=transactions,
                    owner=request.user
                ).exists()
                
                # Check if user has transaction access through business profile
                transaction_profile_access = False
                user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
                
                if user_business_profile and user_business_profile.business_profile:
                    # Check if the user's business profile has access to the transaction
                    from core.models import TransactionAccess
                    transaction_profile_access = TransactionAccess.objects.filter(
                        transaction_id__in=transactions,
                        investor=user_business_profile.business_profile,
                        can_view=True,
                        invitation_accepted=True
                    ).exists()
                
                has_transaction_access = transaction_owner_access or transaction_profile_access
        
        if not (has_direct_access or has_business_access or has_transaction_access):
            logger.warning(f"Access denied for user {request.user.id} to document {document_id}")
            raise PermissionDenied("You don't have permission to view this document")
        
        # Check for specific version in URL
        specific_version = None
        
        # Determine which version to use
        document_version = None
        
        if version_from_url:
            try:
                specific_version = int(version_from_url)
                # Try to find the specific version
                from core.models.document_version import DocumentVersion
                document_version = DocumentVersion.objects.filter(
                    document=document,
                    version_number=specific_version
                ).first()
                
                if document_version:
                    pass
                else:
                    document_version = document.latest_version
            except (ValueError, TypeError):
                document_version = document.latest_version
        else:
            # No specific version, use latest
            document_version = document.latest_version
            
        if not document_version:
            logger.warning(f"get_document_details - No document version found for document {document_id}")
            document_version = document.latest_version  # Fallback to latest as last resort
        
        # Get S3 pre-signed URL for preview/download
        excel_url = None
        watermarked_url = None
        
        if document_version:
            logger.info(f"Generating presigned URL for document {document_id} of type {document.document_type}, version {document_version.version_number}")
            s3_expiration = getattr(settings, 'S3_PRESIGNED_URL_EXPIRATION', 3600)  # Default 1 hour
            success, download_url = generate_presigned_url(
                document_version.document_path,  # Use the selected version's path
                expiration=s3_expiration,
                file_name=document.document_name
            )
            view_as_pdf = can_be_converted_to_pdf(document.document_type)
            if success:          
                # For Excel files, use our secure endpoint with absolute URL
                if document.document_type == 'application/xlsx' or document.document_type == 'application/xls':
                    # Generate absolute URL with token for OnlyOffice (preview purpose)
                    excel_url = generate_secure_document_url(document.id)
                # Handle PDF, DOCX, TXT, and images with watermarking
                elif view_as_pdf:
                    # Use the new watermarking function
                    watermarked_content, watermarked_url, watermark_success, watermark_error = process_document_for_watermarking(
                        document, document_version, request
                    )
                    
                    if not watermark_success:
                        logger.error(f"Failed to process document {document_id} for watermarking: {watermark_error}")
                        raise Exception(f"Failed to process document for watermarking: {watermark_error}")
                    
                    # For PDFs: Return Django view URL instead of presigned S3 URL (bucket is not public)
                    if not document.document_type.startswith('image/'):
                        # Use Django view URL that serves content directly
                        watermarked_url = reverse('view_document', kwargs={'document_id': document.id})
                        # Make it absolute URL if needed
                        if request:
                            watermarked_url = request.build_absolute_uri(watermarked_url)
            else:
                logger.error(f"Failed to generate preview URL for document {document.id}")
        
        dataroom = document.dataroom
        security_settings = {
            'enable_secure_overlay': dataroom.enable_secure_overlay,
            'disable_right_click': dataroom.disable_right_click,
            'disable_left_click': dataroom.disable_left_click
        }

        logger.info(f"Security settings for document {document_id}: {security_settings}")

        transaction_links = get_document_transaction_links(document, document_id)
        
        # Use the selected document version for the response
        response_data = {
            'id': str(document.id),
            'name': document.document_name,
            'document_type': document.document_type,
            'size': document.size,
            'version': document_version.version_number if document_version else document.current_version,
            'latest_version': document.latest_version.version_number if document.latest_version else None,
            'specific_version': specific_version,  # Add the specific version to the response
            'last_modified': document.updated_at.isoformat() if document.updated_at else None,
            'watermarked_url': watermarked_url,  # Temporary URL for viewing
            'owner': f"{document.owner.first_name} {document.owner.last_name}",
            'owner_id': str(document.owner.id),  # Ensure owner_id is a string
            'is_favorite': Favorite.objects.filter(user=request.user, document=document).exists(),
            'is_archived': document.archived,  # Add archived status
            'excel_url': excel_url,
            'can_edit': document.owner == request.user or DocumentAccess.objects.filter(
                document=document,
                access_granted_user=request.user,
                can_edit=True
            ).exists(),
            'can_download': document.owner == request.user or DocumentAccess.objects.filter(
                document=document,
                access_granted_user=request.user,
                can_download=True
            ).exists(),
            'can_print': document.owner == request.user or DocumentAccess.objects.filter(
                document=document,
                access_granted_user=request.user,
                can_print=True
            ).exists(),
            'security_settings': security_settings,
            'transaction_links': transaction_links,  # Add transaction links to the response
            'has_transactions': len(transaction_links) > 0,
            'view_as_pdf': view_as_pdf
        }

        return JsonResponse(response_data)
        
    except Exception as e:
        logger.exception(f"Error processing document {document_id}: {str(e)}")
        return JsonResponse({'error': str(e)}, status=500)

@login_required(login_url='login')
def view_document(request, document_id):
    """
    Serve watermarked PDF from S3 (for PDFs) or cache (for images).
    For PDFs: Check S3 first, if not found, process and store in S3.
    For images: Use cache with token validation (existing behavior).
    """
    try:
        document = get_object_or_404(Document, id=document_id)
        
        # Check if it's an image (use cache) or PDF (use S3)
        if document.document_type.startswith('image/'):
            # Images: Use cache with token validation (existing behavior)
            token = request.GET.get('token')
            cache_key = f'watermarked_pdf_{document_id}_{request.user.id}'
            token_cache_key = f'view_token_{document_id}_{request.user.id}'
            
            # Validate token
            cached_token = cache.get(token_cache_key)
            
            if not token or token != cached_token:
                logger.error(f"Invalid or missing token for document {document_id}")
                return HttpResponse('Access denied', status=403)

            # Check if document exists in cache
            watermarked_content = cache.get(cache_key)
            if watermarked_content:
                response = HttpResponse(watermarked_content, content_type='application/pdf')
                response['Content-Disposition'] = 'inline'
                response['Cache-Control'] = 'no-store, no-cache, must-revalidate, private'
                response['Pragma'] = 'no-cache'
                response['Expires'] = '0'
                cache.delete(token_cache_key)
                
                return response
            else:
                logger.error(f"Access denied for document {document_id}")
                return HttpResponse('Access denied', status=403)
        else:
            # PDFs: Check S3 first, then process if needed
            exists, s3_key = check_watermarked_pdf_exists_in_s3(document_id, request.user.id)
            
            if exists:
                # Download PDF content from S3 and return it
                success, pdf_content = get_watermarked_pdf_content_from_s3(document_id, request.user.id)
                
                if success:
                    logger.info(f"Serving watermarked PDF from S3 for document {document_id}")
                    response = HttpResponse(pdf_content, content_type='application/pdf')
                    response['Content-Disposition'] = 'inline'
                    response['Cache-Control'] = 'no-store, no-cache, must-revalidate, private'
                    response['Pragma'] = 'no-cache'
                    response['Expires'] = '0'
                    return response
                else:
                    logger.error(f"Failed to download watermarked PDF from S3 for document {document_id}: {pdf_content}")
                    # Fall through to processing if download fails
                    exists = False
            
            if not exists:
                # PDF doesn't exist in S3, process it now
                logger.info(f"Watermarked PDF not found in S3 for document {document_id}, processing now...")
                
                # Get the latest document version
                document_version = document.versions.order_by('-version_number').first()
                if not document_version:
                    logger.error(f"No document version found for document {document_id}")
                    return HttpResponse('Document version not found', status=404)
                
                # Process and store in S3
                watermarked_content, watermarked_url, success, error = process_document_for_watermarking(
                    document, document_version, request
                )
                
                if success and watermarked_content:
                    # Return the watermarked content directly (bucket is not public)
                    logger.info(f"Successfully processed and stored watermarked PDF in S3 for document {document_id}")
                    response = HttpResponse(watermarked_content, content_type='application/pdf')
                    response['Content-Disposition'] = 'inline'
                    response['Cache-Control'] = 'no-store, no-cache, must-revalidate, private'
                    response['Pragma'] = 'no-cache'
                    response['Expires'] = '0'
                    return response
                else:
                    logger.error(f"Failed to process watermarked PDF for document {document_id}: {error}")
                    return HttpResponse(f'Error processing document: {error}', status=500)
                    
    except Exception as e:
        logger.error(f"Error serving watermarked document {document_id}: {str(e)}")
        return HttpResponse('Error serving document', status=500)

# Import file serving views from the file_serving module
try:
    from core.views.dataroom.file_serving import (
        serve_pdf,
        get_file_securely
    )
except ImportError:
    # Fallback for when loaded directly (shouldn't happen, but just in case)
    from .file_serving import (
        serve_pdf,
        get_file_securely
    )


# Import archive views from the archive module
try:
    from core.views.dataroom.archive import (
        unarchive_item,
        unarchive_version,
        bulk_archive
    )
except ImportError:
    # Fallback for when loaded directly (shouldn't happen, but just in case)
    from .archive import (
        unarchive_item,
        unarchive_version,
        bulk_archive
    )

# Import transaction views from the transactions module
try:
    from core.views.dataroom.transactions import (
        update_transactions
    )
except ImportError:
    # Fallback for when loaded directly (shouldn't happen, but just in case)
    from .transactions import (
        update_transactions
    )

@login_required(login_url='login')
@require_POST
def create_folder(request):
    """Create a new folder in the dataroom"""
    try:
        # Get user's business profile
        try:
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
                return JsonResponse({'status': 'error', 'message': 'No business profile found'}, status=400)
            
            business_profile = user_business_profile.business_profile
        except Exception as e:
            logger.error(f"Error retrieving business profile for user {request.user.id}: {str(e)}")
            return JsonResponse({'status': 'error', 'message': 'Error retrieving your business profile'}, status=500)
        
        # Get or create dataroom
        try:
            dataroom = ensure_dataroom_exists(business_profile)
        except Exception as e:
            logger.error(f"Failed to ensure dataroom for business profile {business_profile.id}: {str(e)}")
            return JsonResponse({'status': 'error', 'message': 'Error accessing dataroom'}, status=500)
        
        # Check permissions
        if not can_modify_documents(request.user, business_profile):
            return JsonResponse({'status': 'error', 'message': 'You do not have permission to create folders in this dataroom'}, status=403)
        
        # Get folder data from request
        folder_name = request.POST.get('folder_name', '').strip()
        folder_id = request.POST.get('folder_id')  # Parent folder ID
        
        # Validate folder name
        if not folder_name:
            return JsonResponse({'status': 'error', 'message': 'Folder name is required'}, status=400)
        
        # Find parent folder
        parent_folder = None
        if folder_id:
            try:
                parent_folder = Document.objects.get(
                    dataroom=dataroom,
                    id=folder_id,
                    is_folder=True,
                    archived=False
                )
            except Document.DoesNotExist:
                return JsonResponse({
                    'status': 'error',
                    'message': f'Parent folder not found with ID: {folder_id}'
                }, status=404)
        # Check if folder already exists in this location
        existing_folder = Document.objects.filter(
            dataroom=dataroom,
            parent=parent_folder,
            document_name__iexact=folder_name,  # Case-insensitive check
            is_folder=True,
            archived=False
        ).first()
        
        if existing_folder:
            return JsonResponse({
                'status': 'error',
                'message': f'A folder with the name "{folder_name}" already exists in this location (found existing folder: "{existing_folder.document_name}").'
            }, status=400)
        
        # Build document path
        if parent_folder:
            document_path = f"{parent_folder.document_path.rstrip('/')}/{folder_name}/"
        else:
            document_path = f"/{folder_name}/"
        
        # Calculate hierarchy values
        parent_depth = parent_folder.hierarchy_depth if parent_folder else 0
        folder_depth = parent_depth + 1
        
        # Build hierarchy path
        parent_hierarchy_path = parent_folder.hierarchy_path if parent_folder else ''
        folder_hierarchy_path = f"{parent_hierarchy_path}/{folder_name}" if parent_hierarchy_path else folder_name
        
        # Create the folder
        folder = Document.objects.create(
            dataroom=dataroom,
            document_name=folder_name,
            document_path=document_path,
            is_folder=True,
            owner=request.user,
            parent=parent_folder,
            hierarchy_depth=folder_depth,
            hierarchy_path=folder_hierarchy_path
        )
        
        # Return success response
        return JsonResponse({
            'status': 'success',
            'message': 'Folder created successfully',
            'folder': {
                'id': str(folder.id),
                'name': folder.document_name,
                'path': folder.document_path,
                'created_at': folder.created_at.isoformat(),
                'url': f'/dataroom/folders/{folder.id}/'
            }
        })
    except Exception as e:
        logger.error(f"Error creating folder: {str(e)}")
        return JsonResponse({'status': 'error', 'message': f'An unexpected error occurred: {str(e)}'}, status=500)



def process_document_for_watermarking(document, document_version, request, cache_key=None):
    """
    Process a document for watermarking and return the watermarked content and URL.
    For PDFs: Checks S3 first, if exists retrieves from there, otherwise processes and stores.
    For images: Uses cache (existing behavior).
    
    Args:
        document: The document object
        document_version: The document version object
        request: The HTTP request object
        cache_key: Optional custom cache key (if None, will use default)
    
    Returns:
        tuple: (watermarked_content, watermarked_url, success, error_message)
    """
    try:
        # For PDFs: Check S3 first before processing
        if not document.document_type.startswith('image/'):
            exists, s3_key = check_watermarked_pdf_exists_in_s3(document.id, request.user.id)
            
            if exists:
                # Watermarked PDF exists in S3, retrieve it
                logger.info(f"Watermarked PDF found in S3 for document {document.id}, user {request.user.id}, retrieving from S3")
                
                # Generate presigned URL for S3
                url_success, presigned_url = get_watermarked_pdf_presigned_url(
                    document.id,
                    request.user.id,
                    expiration=getattr(settings, 'S3_PRESIGNED_URL_EXPIRATION', 3600)  # Default 1 hour
                )
                
                if url_success:
                    # Download the watermarked PDF from S3
                    import requests
                    try:
                        s3_response = requests.get(presigned_url)
                        s3_response.raise_for_status()
                        watermarked_content = s3_response.content
                        
                        if len(watermarked_content) == 0:
                            logger.warning(f"Watermarked PDF from S3 is empty for document {document.id}, will reprocess")
                            # Fall through to processing
                        else:
                            logger.info(f"Successfully retrieved watermarked PDF from S3 for document {document.id}, user {request.user.id}")
                            return watermarked_content, presigned_url, True, None
                    except requests.exceptions.RequestException as e:
                        logger.warning(f"Failed to retrieve watermarked PDF from S3 for document {document.id}: {str(e)}, will reprocess")
                        # Fall through to processing
                else:
                    logger.warning(f"Failed to generate presigned URL for existing S3 file: {presigned_url}, will reprocess")
                    # Fall through to processing
        
        # If not found in S3 (or is an image), process normally
        # Generate presigned URL for the document version
        s3_expiration = getattr(settings, 'S3_PRESIGNED_URL_EXPIRATION', 3600)  # Default 1 hour
        success, download_url = generate_presigned_url(
            document_version.document_path,
            expiration=s3_expiration,
            file_name=document.document_name
        )
        
        if not success:
            logger.error(f"Failed to generate presigned URL for document {document.id}")
            return None, None, False, "Failed to generate document URL"
        
        # Download content
        import requests
        try:
            response = requests.get(download_url)
            response.raise_for_status()
            content_size = len(response.content)
            
            if content_size == 0:
                raise Exception("Downloaded content is empty")
                
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to download document {document.id} from S3: {str(e)}")
            return None, None, False, f"Failed to download document: {str(e)}"
        
        # Process based on document type
        if document.document_type.startswith('image/'):
            # Handle images
            user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
            if not user_business_profile:
                logger.error(f"No business profile found for user {request.user.id}")
                return None, None, False, "User business profile not found"
                
            user_info = {
                'name': f"{request.user.first_name} {request.user.last_name}",
                'email': request.user.email,
                'company': user_business_profile.business_profile.company_name if user_business_profile else '',
                'access_time': timezone.now().strftime('%Y-%m-%d %H:%M:%S'),
                'ip': get_client_ip(request)
            }
            
            try:
                watermarked_content = watermark_image(response.content, user_info)
            except Exception as e:
                logger.error(f"Failed to watermark image for document {document.id}: {str(e)}")
                return None, None, False, f"Failed to watermark image: {str(e)}"
        else:
            # Handle documents (PDF, DOCX, etc.)
            import tempfile
            import os
            
            try:
                # Create temp files
                file_ext = '.pdf' if document.document_type == 'application/pdf' else '.tmp'
                temp_original = tempfile.NamedTemporaryFile(delete=False, suffix=file_ext)
                temp_watermarked = tempfile.NamedTemporaryFile(delete=False, suffix='.pdf')
                
                # Save original file
                temp_original.write(response.content)
                temp_original.close()
                
                # Convert to PDF if not already PDF
                if document.document_type != 'application/pdf':
                    try:
                        pdf_path = convert_to_pdf(temp_original.name)
                        if not os.path.exists(pdf_path):
                            raise Exception(f"PDF conversion failed - output file not found at {pdf_path}")
                    except Exception as e:
                        logger.error(f"Failed to convert document {document.id} to PDF: {str(e)}")
                        return None, None, False, f"PDF conversion failed: {str(e)}"
                else:
                    pdf_path = temp_original.name
                
                # Add watermark
                user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
                if not user_business_profile:
                    logger.error(f"No business profile found for user {request.user.id}")
                    return None, None, False, "User business profile not found"
                    
                user_info = {
                    'name': f"{request.user.first_name} {request.user.last_name}",
                    'email': request.user.email,
                    'company': user_business_profile.business_profile.company_name if user_business_profile else '',
                    'access_time': timezone.now().strftime('%Y-%m-%d %H:%M:%S'),
                    'ip': get_client_ip(request)
                }
                
                try:
                    watermarked_path = add_watermark_to_pdf(
                        pdf_path,
                        "CONFIDENTIAL",
                        user_info,
                        temp_watermarked.name
                    )
                    if not os.path.exists(watermarked_path):
                        raise Exception(f"Watermarked PDF not found at {watermarked_path}")
                except Exception as e:
                    logger.error(f"Failed to add watermark to PDF for document {document.id}: {str(e)}")
                    return None, None, False, f"Failed to add watermark: {str(e)}"
                
                # Read watermarked content
                try:
                    with open(watermarked_path, 'rb') as f:
                        watermarked_content = f.read()
                        if len(watermarked_content) == 0:
                            raise Exception("Watermarked content is empty")
                except Exception as e:
                    logger.error(f"Failed to read watermarked content for document {document.id}: {str(e)}")
                    return None, None, False, f"Failed to read watermarked content: {str(e)}"
            except Exception as e:
                logger.error(f"Error in document processing for {document.id}: {str(e)}")
                return None, None, False, str(e)
            finally:
                # Clean up temp files for documents
                try:
                    if os.path.exists(temp_original.name):
                        os.unlink(temp_original.name)
                    if document.document_type != 'application/pdf' and 'pdf_path' in locals() and os.path.exists(pdf_path):
                        os.unlink(pdf_path)
                    if os.path.exists(temp_watermarked.name):
                        os.unlink(temp_watermarked.name)        
                except Exception as e:
                    logger.error(f"Error cleaning up temporary files for document {document.id}: {str(e)}")
        
        # Store watermarked content based on document type
        try:
            if not watermarked_content:
                raise Exception("No watermarked content to store")
            
            # For PDFs: Store in S3, for images: Keep in cache (as before)
            if document.document_type.startswith('image/'):
                # Images: Use cache (existing behavior)
                token = str(uuid.uuid4())
                token_cache_key = f'view_token_{document.id}_{request.user.id}'    
                cache_key = f'watermarked_pdf_{document.id}_{request.user.id}'
                
                cache_token_timeout = getattr(settings, 'CACHE_TOKEN_TIMEOUT', 300)  # 5 minutes
                cache_content_timeout = getattr(settings, 'CACHE_WATERMARKED_CONTENT_TIMEOUT', 600)  # 10 minutes
                cache.set(token_cache_key, token, timeout=cache_token_timeout)
                cache.set(cache_key, watermarked_content, timeout=cache_content_timeout)
                
                watermarked_url = f'/dataroom/document/{document.id}/view/?token={token}'
            else:
                # PDFs: Store in S3
                success, s3_key = upload_watermarked_pdf_to_s3(
                    watermarked_content,
                    document.id,
                    request.user.id
                )
                
                if not success:
                    raise Exception(f"Failed to upload watermarked PDF to S3: {s3_key}")
                
                # Generate presigned URL for S3
                url_success, presigned_url = get_watermarked_pdf_presigned_url(
                    document.id,
                    request.user.id,
                    expiration=getattr(settings, 'S3_PRESIGNED_URL_EXPIRATION', 3600)  # Default 1 hour
                )
                
                if not url_success:
                    raise Exception(f"Failed to generate presigned URL: {presigned_url}")
                
                watermarked_url = presigned_url
                logger.info(f"Successfully stored watermarked PDF in S3 for document {document.id}, user {request.user.id}")
        except Exception as e:
            logger.error(f"Failed to store watermarked content for document {document.id}: {str(e)}")
            return None, None, False, f"Failed to store watermarked content: {str(e)}"
        
        return watermarked_content, watermarked_url, True, None
        
    except Exception as e:
        logger.error(f"Error in watermarking process for document {document.id}: {str(e)}")
        return None, None, False, str(e)
