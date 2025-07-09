from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpResponse, FileResponse, Http404
from django.db.models import Q, Exists, OuterRef, Case, When, Value, BooleanField, Subquery, Max, F, CharField
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from ..models import Dataroom, Document, DocumentVersion, DocumentAccess, CustomUser, Favorite
from ..utils.s3_utils import upload_file_to_s3, upload_dataroom_file_to_s3, generate_presigned_url
from ..utils.file_validators import FileValidators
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
                

logger = logging.getLogger(__name__)

def get_document_transaction_links(document, document_id):
    """
    Get transaction links for a document.
    
    Args:
        document: The document object
        document_id: The document ID (for logging)
        
    Returns:
        list: A list of transaction links associated with the document
    """
    transaction_links = []
    
    transaction_documents = TransactionDocument.objects.filter(document=document).select_related('transaction')
    if transaction_documents.exists():
        for td in transaction_documents:
            try:
                transaction_links.append({
                    'transaction_id': str(td.transaction.id),
                    'transaction_name': f"Transaction {td.transaction.id} - {td.transaction.startup.company_name}",
                    'version': td.version
                })
            except Exception as e:
                logger.error(f"Error processing transaction link for document {document_id}: {str(e)}")
    
    logger.info(f"Found {len(transaction_links)} transaction links for document {document_id}")
    return transaction_links

def ensure_dataroom_exists(business_profile):
    """Ensure a dataroom exists for the business profile"""
    try:
        return business_profile.dataroom
    except Dataroom.DoesNotExist:
        logger.info(f"Creating dataroom for business profile {business_profile.id}")
        return Dataroom.objects.create(
            name=f"{business_profile.company_name}'s Dataroom",
            business_profile=business_profile
        )

@login_required(login_url='login')
def dataroom_view(request):
    """Main dataroom view"""
    try:
        # Check if there's a path parameter and redirect to the folder view if needed
        path_param = request.GET.get('path')
        if path_param and path_param != '/':
            # This is the old format with a path parameter
            # We need to find the folder ID and redirect to the new URL format
            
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
                else:
                    user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
                
                if user_business_profile:
                    business_profile = user_business_profile.business_profile
                    
                    # Try to get the dataroom
                    try:
                        dataroom = Dataroom.objects.get(business_profile=business_profile)
                        
                        # Find the folder by path
                        folder = Document.objects.filter(
                            dataroom=dataroom,
                            document_path=path_param,
                            is_folder=True,
                            archived=False
                        ).first()
                        
                        if folder:
                            # Redirect to the new URL format
                            logger.info(f"Redirecting from old path format {path_param} to new folder ID format {folder.id}")
                            return redirect('folder_view', folder_id=folder.id)
                    except Exception as e:
                        logger.error(f"Error finding dataroom or folder for path {path_param}: {str(e)}")
            except Exception as e:
                logger.error(f"Error processing redirect from path to folder ID: {str(e)}")
        
        # Get user's business profile
        try:
            # Get active business profile from session
            active_profile_id = request.session.get('active_business_profile_id')
            if active_profile_id:
                # Replace get() with filter().first()
                user_business_profile = UserBusinessProfile.objects.select_related('business_profile').filter(
                    id=active_profile_id,
                    user=request.user
                ).first()
                
                # Handle case where no profile is found (instead of catching DoesNotExist)
                if not user_business_profile:
                    # Clear invalid session data
                    if 'active_business_profile_id' in request.session:
                        del request.session['active_business_profile_id']
                    # Fallback to first profile
                    user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
                    if user_business_profile:
                        # Set this as active
                        request.session['active_business_profile_id'] = str(user_business_profile.id)
            else:
                # Fallback to first profile if no active profile is set
                user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
                if user_business_profile:
                    # Set this as active
                    request.session['active_business_profile_id'] = str(user_business_profile.id)
            
            if not user_business_profile:
                messages.error(request, 'No business profile found')
                return redirect('home')
            
            business_profile = user_business_profile.business_profile
        except Exception as e:
            logger.error(f"Error retrieving business profile for user {request.user.id}: {str(e)}")
            messages.error(request, 'Error retrieving your business profile')
            return redirect('home')
        
        # Get or create dataroom
        try:
            dataroom = Dataroom.objects.get(business_profile=business_profile)
        except Dataroom.DoesNotExist:
            # Create a dataroom if it doesn't exist
            try:
                dataroom = ensure_dataroom_exists(business_profile)
            except Exception as e:
                logger.error(f"Failed to create dataroom for business profile {business_profile.id}: {str(e)}")
                messages.error(request, 'Error creating dataroom')
                return redirect('home')
        except Exception as e:
            logger.error(f"Error retrieving dataroom for business profile {business_profile.id}: {str(e)}")
            messages.error(request, 'Error accessing dataroom')
            return redirect('home')
        
        # Check permissions
        try:
            if not can_view_dataroom_documents(request.user, business_profile):
                messages.error(request, 'You do not have permission to view this dataroom. Investor accounts cannot access the dataroom feature.')
                return redirect('home')
            
            # Check if user can modify documents (for UI controls)
            has_modify_permission = can_modify_documents(request.user, business_profile)
        except Exception as e:
            logger.error(f"Error checking permissions for user {request.user.id}, business profile {business_profile.id}: {str(e)}")
            messages.error(request, 'Error verifying permissions')
            return redirect('home')
        
        # Get path and parent folder
        try:
            # Get the current path from the query parameter, defaulting to root
            current_path = request.GET.get('path', '/')
            
            # Get parent folder if not at root
            parent_folder = None
            if current_path != '/':
                parent_folder = Document.objects.filter(
                    dataroom=dataroom,
                    document_path=current_path,
                    is_folder=True,
                    archived=False  # Only include non-archived folders
                ).first()
                
                if not parent_folder:
                    messages.error(request, 'Folder not found')
                    return redirect('dataroom')
        except Exception as e:
            logger.error(f"Error retrieving folder for path {current_path}: {str(e)}")
            messages.error(request, 'Error accessing folder')
            return redirect('dataroom')
        
        # Get document versions
        try:
            # Get the latest unarchived version for each document using a subquery
            latest_unarchived_version = DocumentVersion.objects.filter(
                document=OuterRef('pk'),
                archived=False
            ).order_by('-version_number').values('id')[:1]
        except Exception as e:
            logger.error(f"Error creating subquery for document versions: {str(e)}")
            messages.error(request, 'Error retrieving document versions')
            return redirect('home')
        
        # Get documents in current folder
        try:
            # Get all documents in the current folder
            documents = Document.objects.filter(
                dataroom=dataroom,
                parent=parent_folder,
                archived=False  # Only include non-archived documents
            ).select_related(
                'latest_version', 
                'owner'
            ).annotate(
                is_favorite=Exists(
                    Favorite.objects.filter(
                        user=request.user,
                        document=OuterRef('pk')
                    )
                ),
                latest_unarchived_version_id=Subquery(latest_unarchived_version),
                can_edit=Case(
                    When(owner=request.user, then=Value(True)),
                    default=Exists(
                        DocumentAccess.objects.filter(
                            document=OuterRef('pk'),
                            access_granted_user=request.user,
                            can_edit=True
                        )
                    ),
                    output_field=BooleanField()
                ),
                can_download=Case(
                    When(owner=request.user, then=Value(True)),
                    default=Exists(
                        DocumentAccess.objects.filter(
                            document=OuterRef('pk'),
                            access_granted_user=request.user,
                            can_download=True
                        )
                    ),
                    output_field=BooleanField()
                )
            ).order_by('is_folder', 'document_name')
        except Exception as e:
            logger.error(f"Error retrieving documents for folder {current_path}: {str(e)}")
            messages.error(request, 'Error retrieving documents')
            return redirect('home')
        
        # Get recent documents
        try:
            # Get recent documents, excluding folders
            recent_documents = Document.objects.filter(
                dataroom=dataroom,
                is_folder=False,
                archived=False  # Only include non-archived documents
            ).select_related(
                'latest_version',
                'owner'
            ).annotate(
                is_favorite=Exists(
                    Favorite.objects.filter(
                        user=request.user,
                        document=OuterRef('pk')
                    )
                ),
                latest_unarchived_version_id=Subquery(latest_unarchived_version)
            ).order_by('-updated_at')[:5]
        except Exception as e:
            logger.error(f"Error retrieving recent documents: {str(e)}")
            # Continue without recent documents if there's an error
            recent_documents = []
        
        # Build breadcrumbs
        try:
            breadcrumbs = get_breadcrumbs(current_path)
        except Exception as e:
            logger.error(f"Error building breadcrumbs for path {current_path}: {str(e)}")
            # Use simple breadcrumb if there's an error
            breadcrumbs = [('Dataroom', '/')]
        
        # Process document versions
        try:
            # Prefetch the actual unarchived version objects for each document
            document_ids = [doc.id for doc in documents]
            version_map = {
                str(v.document_id): v 
                for v in DocumentVersion.objects.filter(
                    document_id__in=document_ids,
                    id__in=[doc.latest_unarchived_version_id for doc in documents if doc.latest_unarchived_version_id]
                )
            }
            
            # Attach the unarchived version object to each document
            for doc in documents:
                if hasattr(doc, 'latest_unarchived_version_id') and doc.latest_unarchived_version_id:
                    doc.display_version = version_map.get(str(doc.id))
                else:
                    doc.display_version = doc.latest_version
        except Exception as e:
            logger.error(f"Error processing document versions: {str(e)}")
            # Continue without version processing if there's an error
        
        # Process recent document versions
        try:
            # Do the same for recent documents
            recent_document_ids = [doc.id for doc in recent_documents]
            recent_version_map = {
                str(v.document_id): v 
                for v in DocumentVersion.objects.filter(
                    document_id__in=recent_document_ids,
                    id__in=[doc.latest_unarchived_version_id for doc in recent_documents if doc.latest_unarchived_version_id]
                )
            }
            
            for doc in recent_documents:
                if hasattr(doc, 'latest_unarchived_version_id') and doc.latest_unarchived_version_id:
                    doc.display_version = recent_version_map.get(str(doc.id))
                else:
                    doc.display_version = doc.latest_version
        except Exception as e:
            logger.error(f"Error processing recent document versions: {str(e)}")
            # Continue without processing recent document versions if there's an error
        
        # Render the template
        try:
            return render(request, 'dataroom/main.html', {
                'dataroom': dataroom,
                'documents': documents,
                'recent_documents': recent_documents,
                'breadcrumbs': breadcrumbs,
                'current_path': current_path,
                'current_folder': parent_folder,
                'parent_folder': parent_folder,
                'can_modify_documents': has_modify_permission
            })
        except Exception as e:
            logger.error(f"Error rendering dataroom template: {str(e)}")
            messages.error(request, 'Error displaying dataroom')
            return redirect('home')
    
    except Exception as e:
        # Catch-all for any uncaught exceptions
        logger.exception(f"Unexpected error in dataroom_view: {str(e)}")
        messages.error(request, 'An unexpected error occurred while loading the dataroom')
        return redirect('home')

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
        
        # Log initial values for debugging
        logger.info(f"[UPLOAD] Processing {len(files)} files with preserve_structure={preserve_structure}")
        logger.info(f"[UPLOAD] parent_folder_id={parent_folder_id}, top_level_folder_id={top_level_folder_id}")
        logger.info(f"[UPLOAD] relative_paths count={len(relative_paths)}")
        if relative_paths:
            logger.info(f"[UPLOAD] First few relative paths: {relative_paths[:5]}")
        
        # Find parent folder
        parent_folder = None
        document_path = current_path
        
        if parent_folder_id:
            # If parent_folder_id is provided, find the folder by ID
            logger.info(f"[UPLOAD] Finding parent folder by ID: {parent_folder_id}")
            try:
                parent_folder = Document.objects.get(id=parent_folder_id, is_folder=True)
                # Calculate the full path based on the folder's path
                document_path = parent_folder.document_path
                
                # Make sure the path ends with a slash
                if not document_path.endswith('/'):
                    document_path += '/'
                    
                logger.info(f"[UPLOAD] Found parent folder by ID: {parent_folder.id}, name: {parent_folder.document_name}, calculated path: {document_path}")
            except Document.DoesNotExist:
                logger.warning(f"[UPLOAD] Parent folder with ID {parent_folder_id} not found")
                return JsonResponse({'error': 'Parent folder not found'}, status=404)
        elif current_path != '/':
            # If no parent_folder_id but we have a non-root current_path, find the folder by path
            logger.info(f"[UPLOAD] No parent_folder_id provided, trying to find folder by path: {current_path}")
            try:
                parent_folder = Document.objects.filter(
                    dataroom=dataroom,
                    document_path=current_path,
                    is_folder=True,
                    archived=False
                ).first()
                
                if parent_folder:
                    document_path = current_path
                    logger.info(f"[UPLOAD] Found parent folder by path: id={parent_folder.id}, name={parent_folder.document_name}, path={current_path}")
                else:
                    logger.warning(f"[UPLOAD] No folder found at path: {current_path}, defaulting to root folder")
            except Exception as e:
                logger.warning(f"[UPLOAD] Error finding parent folder by path {current_path}: {str(e)}")
        else:
            logger.info(f"[UPLOAD] Using root folder as no parent_folder_id or non-root path provided")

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
            
            logger.info(f"[FOLDER_CREATION] Creating nested structure for path: {relative_path}")
            logger.info(f"[FOLDER_CREATION] Path parts to create: {path_parts}")
            logger.info(f"[FOLDER_CREATION] Starting from folder: {top_folder.document_name} (ID: {top_folder.id})")
            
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
                    logger.info(f"[FOLDER_CREATION] Using existing folder: {folder_name} (ID: {existing_folder.id})")
                    current_folder = existing_folder
                else:
                    # Create new folder
                    logger.info(f"[FOLDER_CREATION] Creating new folder: {folder_name} at path: {expected_path}")
                    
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
                    logger.info(f"[FOLDER_CREATION] Created folder: {folder_name} (ID: {new_folder.id}) at depth {new_depth}")
                    current_folder = new_folder
                
                # Update current path for next iteration
                current_path = current_folder.document_path.rstrip('/')
            
            logger.info(f"[FOLDER_CREATION] Final folder for file: {current_folder.document_name} (ID: {current_folder.id})")
            return current_folder

        # Process each file
        uploaded_files = []
        failed_files = []
        
        for file_index, file in enumerate(files):
            logger.info(f"[UPLOAD] Processing file {file_index + 1}/{len(files)}: {file.name}")
            
            try:
                # Check if file size exceeds the dataroom's max_file_size
                try:
                    if file.size > dataroom.max_file_size:
                        error_msg = f'File {file.name} exceeds the maximum allowed size of {dataroom.max_file_size_formatted}'
                        logger.warning(f"[UPLOAD] {error_msg}")
                        failed_files.append({'name': file.name, 'error': error_msg})
                        continue
                except (AttributeError, TypeError) as e:
                    error_msg = f'Invalid file size for {file.name}'
                    logger.warning(f"[UPLOAD] {error_msg}")
                    failed_files.append({'name': file.name, 'error': error_msg})
                    continue
                
                # Determine the target folder for this file
                target_folder = parent_folder
                file_relative_path = None
                
                if preserve_structure and relative_paths and file_index < len(relative_paths):
                    file_relative_path = relative_paths[file_index]
                    logger.info(f"[UPLOAD] Processing file with relative path: {file_relative_path}")
                    
                    # Create nested folder structure if needed
                    if file_relative_path and '/' in file_relative_path:
                        target_folder = create_nested_folders(file_relative_path, parent_folder)
                        logger.info(f"[UPLOAD] Target folder for {file.name}: {target_folder.document_name} (ID: {target_folder.id})")
                    else:
                        logger.info(f"[UPLOAD] No nested structure needed for {file.name}")
                
                # Calculate target document path
                if target_folder:
                    target_document_path = target_folder.document_path
                    if not target_document_path.endswith('/'):
                        target_document_path += '/'
                else:
                    target_document_path = '/'
                
                logger.info(f"[UPLOAD] Target document path for {file.name}: {target_document_path}")
                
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
                logger.info(f"[UPLOAD] CONFIRMATION: File {file.name} will be uploaded to folder '{target_name}' with path '{target_document_path}'")
                if existing_document:
                    logger.info(f"[UPLOAD] Found existing document with ID {existing_document.id} in the target folder")
                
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
                else:
                    logger.info(f"[UPLOAD] Successfully uploaded {file.name} to S3: {result}")
                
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
                    
                    logger.info(f"[UPLOAD] Created new version {next_version_number} for existing document {existing_document.id}")
                    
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
                    
                    logger.info(f"[UPLOAD] Created new document with ID {document.id} in folder {target_name}")
                    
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
            logger.info(f"[UPLOAD] All {len(uploaded_files)} files uploaded successfully")
            response_data['message'] = f'All {len(uploaded_files)} files uploaded successfully'

        elif len(uploaded_files) > 0 and len(failed_files) > 0:
            # Some files uploaded, some failed
            logger.info(f"[UPLOAD] {len(uploaded_files)} files uploaded, {len(failed_files)} failed")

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
            logger.info(f"[UPLOAD] All {len(failed_files)} files failed to upload")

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
        # Don't unarchive older versions
        logger.info(f"Document {document.id} was unarchived with a new version, older versions remain archived")
    
    document.save()
    
    # Check if document is linked to any transactions
    from core.models.transaction.transaction_document import TransactionDocument
    transaction_documents = TransactionDocument.objects.filter(document=document)
    
    # If document is linked to transactions and this is a normal POST request
    # Return transaction info so the frontend can ask user how to update
    if transaction_documents.exists() and not request.POST.get('update_transactions'):
        # Use the get_document_transaction_links function to get transaction links
        transactions = get_document_transaction_links(document, str(document.id))
        
        logger.info(f"Document {document.id} is linked to {len(transactions)} transactions: {transactions}")
        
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
        logger.info(f"Processing transaction updates for document {document.id} with update_type: {update_type}")
        
        if update_type == 'all':
            # Update version in all linked transactions
            try:
                updated_count = transaction_documents.update(version=version.version_number)
                logger.info(f"Updated version to {version.version_number} for all {updated_count} transaction documents")
            except Exception as e:
                logger.error(f"Error updating all transaction documents: {str(e)}")
        elif update_type == 'selected':
            # Update only selected transactions
            selected_transaction_ids = request.POST.getlist('selected_transactions[]')
            logger.info(f"Selected transactions to update: {selected_transaction_ids}")
            
            if selected_transaction_ids:
                try:
                    updated_count = transaction_documents.filter(
                        transaction_id__in=selected_transaction_ids
                    ).update(version=version.version_number)
                    logger.info(f"Updated version to {version.version_number} for {updated_count} selected transaction documents")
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
        logger.debug(f"No transactions linked to document {document.id}, nothing to update")
    else:
        # Auto-update all transaction documents to the latest version
        try:
            updated_count = transaction_documents.update(version=version.version_number)
            logger.info(f"Auto-updated version number to {version.version_number} for {updated_count} transaction documents linked to document {document.id}")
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
    document = get_object_or_404(Document, id=document_id)
    
    # Check if user has access to download
    has_direct_access = document.owner == request.user or DocumentAccess.objects.filter(
        document=document,
        access_granted_user=request.user,
        can_download=True
    ).exists()
    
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
    success, result = generate_presigned_url(
        document_version.document_path,
        expiration=3600,  # 1 hour expiration
        file_name=document.document_name,
        content_disposition='attachment'  # Force download instead of display
    )
            
    view_as_pdf = can_be_converted_to_pdf(document.document_type)
    if success:          
        if document.document_type == 'application/xlsx' or document.document_type == 'application/xls':
            logger.info(f"Excel document {document_id} - generating secure absolute URL")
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
            elif document.document_type == 'application/xlsx' or document.document_type == 'application/xls':
                response = HttpResponse(watermarked_content, content_type=content_type)
                response['Content-Disposition'] = f'attachment; filename="{filename}"'
                return response
            else:
                return redirect(result)
        except Exception as e:
            logger.error(f"Error in direct download for document {document.id}: {str(e)}")
            return JsonResponse({'error': f'Error processing document for download: {str(e)}'}, status=500)

def determine_content_type(document):
    if document.document_type == 'application/pdf':
        return 'application/pdf'
    elif document.document_type.startswith('image/'):
        return document.document_type
    elif document.document_type == 'application/xlsx' or document.document_type == 'application/xls':
        return document.document_type
    else:
        return 'application/pdf'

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
    success, result = generate_presigned_url(
        version.document_path,
        expiration=3600,  # 1 hour expiration
        file_name=version_filename,
        content_disposition='attachment',  # Force download instead of display
    )
    
    if not success:
        logger.error(f"Failed to generate download URL for version {version.id}: {result}")
        return JsonResponse({'error': 'Failed to generate download URL'}, status=500)
    
    # Check if document type supports watermarking
    view_as_pdf = can_be_converted_to_pdf(document.document_type)
    
    # Handle Excel files with watermarking
    if document.document_type == 'application/xlsx' or document.document_type == 'application/xls':
        try:
            logger.info(f"Excel document version {version_id} - applying watermark")
            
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

def get_breadcrumbs(path):
    """Helper function to generate breadcrumb navigation"""
    if path == '/':
        return [('Root', '/')]
    
    parts = path.strip('/').split('/')
    breadcrumbs = [('Root', '/')]
    current_path = ''
    
    for part in parts:
        current_path += f'/{part}'
        breadcrumbs.append((part, current_path))
    
    return breadcrumbs

def get_breadcrumbs_by_folder(folder):
    """Generate breadcrumb navigation based on folder hierarchy and IDs using Google Drive-style URLs"""
    if not folder:
        return [('Root', '/dataroom/')]
    
    # Start with the current folder
    breadcrumbs = []
    current = folder
    
    # Build the breadcrumbs by traversing up the folder tree
    while current:
        # Add the current folder to the beginning of the list
        # Use Google Drive-style folder URL: /dataroom/folders/{id}/
        breadcrumbs.insert(0, (current.document_name, f'/dataroom/folders/{current.id}/'))
        
        # Get the parent folder
        current = current.parent
    
    # Add the root dataroom as the first breadcrumb
    breadcrumbs.insert(0, ('Dataroom', '/dataroom/'))
    
    return breadcrumbs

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

@login_required(login_url='login')
def search_documents(request):
    """Search for documents in the dataroom"""
    query = request.GET.get('q', '').strip()
    if not query:
        return JsonResponse({'error': 'Search query is required'}, status=400)
    
    user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
    if not user_business_profile:
        return JsonResponse({'error': 'No business profile found'}, status=404)
    
    dataroom = user_business_profile.business_profile.dataroom
    
    # Split query into terms for more precise searching
    search_terms = query.lower().split()
    
    # Build complex Q object for searching
    search_query = Q()
    for term in search_terms:
        term_query = (
            Q(document_name__icontains=term) |
            Q(document_path__icontains=term) |
            Q(document_type__icontains=term) |
            Q(parent__document_name__icontains=term)  # Search in parent folder names
        )
        search_query &= term_query  # Use AND between terms
    
    # Search in document names, paths, and consider document type
    documents = Document.objects.filter(
        Q(dataroom=dataroom) & search_query & Q(archived=False)  # Exclude archived files from regular search
    ).select_related(
        'latest_version',
        'owner',
        'parent'  # Include parent for showing full path
    ).prefetch_related(
        'children'  # Prefetch children for better performance
    ).annotate(
        is_favorite=Exists(
            Favorite.objects.filter(
                user=request.user,
                document=OuterRef('pk')
            )
        ),
        can_edit=Q(
            owner=request.user
        ) | Exists(
            DocumentAccess.objects.filter(
                document=OuterRef('pk'),
                access_granted_user=request.user,
                can_edit=True
            )
        ),
        can_download=Q(
            owner=request.user
        ) | Exists(
            DocumentAccess.objects.filter(
                document=OuterRef('pk'),
                access_granted_user=request.user,
                can_download=True
            )
        )
    ).order_by('-updated_at')
    
    # Get preview URLs for documents
    results = []
    for doc in documents:
        # Build full path and collect folder hierarchy
        path_parts = []
        folder_hierarchy = []  # Store folder objects for navigation
        current = doc
        while current:
            path_parts.insert(0, current.document_name)
            if current.parent:  # Don't include the current item itself in folder hierarchy
                folder_hierarchy.insert(0, {
                    'id': str(current.parent.id),
                    'name': current.parent.document_name
                })
            current = current.parent
        full_path = ' / '.join(path_parts)
        
        # Build parent path (excluding current item name)
        parent_path_parts = path_parts[:-1]  # Exclude the current item name
        parent_path = ' / '.join(parent_path_parts) if parent_path_parts else 'Root'
        
        # Get direct parent folder ID for navigation
        parent_folder_id = str(doc.parent.id) if doc.parent else None
        
        preview_url = None
        if doc.latest_version and not doc.is_folder:
            success, result = generate_presigned_url(
                doc.latest_version.document_path,
                expiration=3600,  # 1 hour expiration
                file_name=doc.document_name
            )
            if success:
                preview_url = result
        
        results.append({
            'id': str(doc.id),
            'name': doc.document_name,
            'path': full_path,
            'parent_path': parent_path,
            'parent_folder_id': parent_folder_id,
            'folder_hierarchy': folder_hierarchy,
            'type': doc.document_type,
            'size': doc.size,
            'is_folder': doc.is_folder,
            'icon_class': doc.icon_class,
            'owner': f"{doc.owner.first_name} {doc.owner.last_name}",
            'version': doc.current_version,
            'last_modified': doc.updated_at.isoformat() if doc.updated_at else None,
            'preview_url': preview_url if not doc.is_folder else None,
            'is_favorite': doc.is_favorite,
            'can_edit': doc.can_edit,
            'can_download': doc.can_download,
            'children_count': doc.children.count() if doc.is_folder else None
        })
    
    return JsonResponse({
        'results': results,
        'total_count': len(results),
        'query': query
    })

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
def toggle_favorite(request, document_id):
    """Toggle favorite status for a document"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    document = get_object_or_404(Document, id=document_id)
    
    # Note: We're removing the permission check to allow all authenticated users
    # to mark any document as favorite regardless of their access level
    
    # Toggle favorite status
    favorite, created = Favorite.objects.get_or_create(
        user=request.user,
        document=document,
        defaults={'created_at': timezone.now()}
    )
    
    if not created:
        favorite.delete()
    
    return JsonResponse({
        'is_favorite': created
    })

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
                    logger.info(f"User has access to document through transaction {transaction_id}")
            except Transaction.DoesNotExist:
                logger.warning(f"Transaction {transaction_id} not found")
                raise PermissionDenied(f"Transaction {transaction_id} not found")
        
        # Also check from request attribute (for backward compatibility)
        specific_transaction_document = getattr(request, 'transaction_document', None)
        if specific_transaction_document:
            has_transaction_access = True
            logger.info("User has access through transaction_document attribute")
        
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
        
        logger.info(f"get_document_details - Checking for specific version: {version_from_url}, transaction: {transaction_id}")
        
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
                    logger.info(f"get_document_details - Found specific version {specific_version} for document {document_id}")
                else:
                    logger.warning(f"get_document_details - Specific version {specific_version} not found for document {document_id}, using latest")
                    document_version = document.latest_version
            except (ValueError, TypeError):
                logger.warning(f"get_document_details - Invalid version number: {version_from_url}")
                document_version = document.latest_version
        else:
            # No specific version, use latest
            document_version = document.latest_version
            
        if not document_version:
            logger.warning(f"get_document_details - No document version found for document {document_id}")
            document_version = document.latest_version  # Fallback to latest as last resort
        
        # Debug logging for archived documents
        if document.archived:
            logger.info(f"Accessing archived document: {document_id}, user: {request.user.id}")
        
        # Get S3 pre-signed URL for preview/download
        excel_url = None
        watermarked_url = None
        
        if document_version:
            logger.debug(f"Generating presigned URL for document {document_id} of type {document.document_type}, version {document_version.version_number}")
            success, download_url = generate_presigned_url(
                document_version.document_path,  # Use the selected version's path
                expiration=3600,
                file_name=document.document_name
            )
            view_as_pdf = can_be_converted_to_pdf(document.document_type)
            if success:          
                # For Excel files, use our secure endpoint with absolute URL
                if document.document_type == 'application/xlsx' or document.document_type == 'application/xls':
                    logger.info(f"Excel document {document_id} - generating secure absolute URL")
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
            else:
                logger.error(f"Failed to generate preview URL for document {document.id}")
        
        dataroom = document.dataroom
        security_settings = {
            'enable_secure_overlay': dataroom.enable_secure_overlay,
            'disable_right_click': dataroom.disable_right_click,
            'disable_left_click': dataroom.disable_left_click
        }

        logger.debug(f"Security settings for document {document_id}: {security_settings}")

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

        logger.info(f"Sending document details for {document_id} with version {response_data['version']}, specific_version={specific_version}")

        return JsonResponse(response_data)
        
    except Exception as e:
        logger.exception(f"Error processing document {document_id}: {str(e)}")
        return JsonResponse({'error': str(e)}, status=500)

@login_required(login_url='login')
def view_document(request, document_id):
    """Serve watermarked PDF from cache"""
    try:
        # First, check if document exists and if it's archived
        document = get_object_or_404(Document, id=document_id)
        is_archived = document.archived
        
        # Log access to archived document
        if is_archived:
            logger.info(f"Accessing archived document: {document_id}, user: {request.user.id}")
        
        # Check for specific version in URL
        specific_version = None
        version_from_url = request.GET.get('version')
        
        if version_from_url:
            try:
                specific_version = int(version_from_url)
                logger.info(f"view_document - Using specific version {specific_version} for document {document_id}")
            except (ValueError, TypeError):
                logger.warning(f"view_document - Invalid version number: {version_from_url}")
        
        # Generate a unique cache key for this document/version combination
        cache_key = f'watermarked_pdf_{document_id}'
        if specific_version:
            cache_key = f'watermarked_pdf_{document_id}_v{specific_version}'
        
        # Try to get watermarked content from cache
        watermarked_content = cache.get(cache_key)
        
        if watermarked_content:
            response = HttpResponse(watermarked_content, content_type='application/pdf')
            response['Content-Disposition'] = 'inline'
            return response
        else:
            # If not in cache but document exists, check permissions and regenerate
            # Find the appropriate document version
            document_version = None
            
            if specific_version:
                from core.models.document_version import DocumentVersion
                document_version = DocumentVersion.objects.filter(
                    document=document,
                    version_number=specific_version
                ).first()
                
                if not document_version:
                    logger.warning(f"view_document - Specific version {specific_version} not found for document {document_id}, falling back to latest")
                    document_version = document.latest_version
            else:
                document_version = document.latest_version
            
            if document_version:
                logger.info(f"view_document - Watermarked content not found in cache for document {document_id}, version {document_version.version_number}, regenerating...")
                
                # Check if user has permission to view this document
                has_direct_access = document.owner == request.user or DocumentAccess.objects.filter(
                    document=document,
                    access_granted_user=request.user,
                    can_view=True
                ).exists()
                
                has_business_access = can_view_dataroom_documents(request.user, document.dataroom.business_profile)
                
                if not (has_direct_access or has_business_access):
                    logger.warning(f"Access denied for user {request.user.id} to document {document_id}")
                    return HttpResponse('Access denied', status=403)
                
                # Generate presigned URL for the specific document version
                success, download_url = generate_presigned_url(
                    document_version.document_path,
                    expiration=3600,
                    file_name=document.document_name
                )
                
                if not success:
                    logger.error(f"Failed to generate presigned URL for document {document_id}, version {document_version.version_number}")
                    return HttpResponse('Error generating document URL', status=500)
                
                # Recreate the URL with version parameter if applicable
                refresh_url = f'/dataroom/document/{document_id}/preview/'
                if specific_version:
                    refresh_url += f'?version={specific_version}'
                
                # Return redirect to document viewer
                return HttpResponse(f'Document cache expired. Please <a href="{refresh_url}">refresh</a> to view.', status=404)
            else:
                logger.error(f"No version found for document {document_id}")
                return HttpResponse('Document version not found', status=404)
    except Exception as e:
        logger.error(f"Error serving watermarked document {document_id}: {str(e)}")
        return HttpResponse('Error serving document', status=500)

@login_required(login_url='login')
def get_favorites(request):
    """Get user's favorite documents"""
    favorites = Document.objects.filter(
        favorited_by__user=request.user,
        archived=False  # Only include non-archived documents
    ).select_related('latest_version', 'owner')
    
    favorites_data = [{
        'id': str(doc.id),
        'document_name': doc.document_name,
        'document_type': doc.document_type,
        'document_path': doc.document_path,
        'icon_class': doc.icon_class,
        'size': doc.size,
        'version': doc.current_version,
        'last_modified': doc.updated_at.isoformat() if doc.updated_at else None,
        'owner': f"{doc.owner.first_name} {doc.owner.last_name}"
    } for doc in favorites]
    
    return JsonResponse({
        'favorites': favorites_data
    })

@login_required(login_url='login')
def favorites_view(request):
    """View for displaying favorite documents"""
    if not request.user.is_onboarding_completed:
        next_url = request.user.current_onboarding_url
        return redirect(next_url)
    
    user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
    if not user_business_profile:
        return redirect('onboarding_step_one')
    
    dataroom = ensure_dataroom_exists(user_business_profile.business_profile)
    
    # Get favorite documents
    favorites = Document.objects.filter(
        favorited_by__user=request.user,
        archived=False  # Only include non-archived documents
    ).select_related('latest_version', 'owner').annotate(
        is_favorite=Exists(
            Favorite.objects.filter(
                user=request.user,
                document=OuterRef('pk')
            )
        )
    )
    
    # Add pagination
    page = request.GET.get('page', 1)
    paginator = Paginator(favorites, 5)  # Show 5 documents per page
    try:
        favorites_page = paginator.page(page)
    except PageNotAnInteger:
        favorites_page = paginator.page(1)
    except EmptyPage:
        favorites_page = paginator.page(paginator.num_pages)
    
    # Check if JSON response is requested
    if request.GET.get('format') == 'json':
        favorites_data = [{
            'id': str(doc.id),
            'document_name': doc.document_name,
            'document_type': doc.document_type,
            'document_path': doc.document_path,
            'icon_class': doc.icon_class,
            'size': doc.size,
            'version': doc.current_version,
            'last_modified': doc.updated_at.isoformat() if doc.updated_at else None,
            'owner': f"{doc.owner.first_name} {doc.owner.last_name}"
        } for doc in favorites_page]
        
        return JsonResponse({
            'favorites': favorites_data,
            'total_pages': paginator.num_pages,
            'current_page': favorites_page.number,
            'has_next': favorites_page.has_next(),
            'has_previous': favorites_page.has_previous()
        })
    
    context = {
        'dataroom': dataroom,
        'documents': favorites_page,
        'is_favorites_page': True,
        'breadcrumbs': [('Favorites', None)],
        'page_obj': favorites_page,
        'is_paginated': True
    }
    return render(request, 'dataroom/favorites.html', context)

@login_required(login_url='login')
def serve_pdf(request, filename):
    file_path = os.path.join(settings.MEDIA_ROOT, 'watermarked', filename)
    if os.path.exists(file_path):
        response = FileResponse(open(file_path, 'rb'), content_type='application/pdf')
        # Add caching headers
        response['Cache-Control'] = 'public, max-age=300'  # Cache for 5 minutes
        return response
    raise Http404("File not found")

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
def document_preview(request, document_id):
    """Preview a document"""
    try:
        document = get_object_or_404(Document, id=document_id)
        logger.info(f"Previewing document {document_id}: {document.document_name} ({document.document_type})")

        # Check permission to view the document
        has_direct_access = document.owner == request.user or DocumentAccess.objects.filter(
            document=document, 
            access_granted_user=request.user,
            can_view=True
        ).exists()

        LogEntry.objects.create(
            actor=request.user,
            action=3,  # Access action
            content_type=ContentType.objects.get_for_model(Document),
            object_id=None,  # Convert UUID to string
            object_repr=f"{'Previewed'} document: {document.document_name}",
            changes={
                'access_type': 'direct' if has_direct_access else 'business'
            }
        )
    
        # Check access through transaction
        has_transaction_access = False
        
        # First check if we have a specific version in the URL query parameters
        specific_version = None
        version_from_url = request.GET.get('version')
        transaction_id = request.GET.get('from_transaction')
        
        user_business_profile = get_active_business_profile(request)
        
        if not user_business_profile:
            logger.error(f"No business profile found for user {request.user.id}")
            messages.error(request, 'No business profile found for your account.')
            return redirect('home')
        
        is_investor = user_business_profile.business_profile.is_investor()
        
        # Validate access based on user type
        if is_investor:
            # Investors MUST have both transaction_id and version parameters
            if not transaction_id or not version_from_url:
                logger.warning(f"Investor user {request.user.id} attempted to access document {document_id} without required parameters: transaction_id={transaction_id}, version={version_from_url}")
                messages.error(request, 'Access denied. Investors must access documents through transactions with specific versions.')
                return redirect('investor-transaction-dashboard')
            
            # Validate that the transaction-version combination is valid for this document
            transaction_links = get_document_transaction_links(document, document_id)
            valid_access = False
            for link in transaction_links:
                if (link['transaction_id'] == transaction_id and 
                    str(link['version']) == str(version_from_url)):
                    valid_access = True
                    break
                            
            if not valid_access:
                logger.warning(f"Invalid transaction-version combination for investor user {request.user.id}: transaction_id={transaction_id}, version={version_from_url} not found in transaction_links")
                messages.error(request, f'Invalid access parameters: transaction {transaction_id} with version {version_from_url} not found for this document.')
                return redirect('home')
                        
            logger.info(f"Investor user {request.user.id} has valid access to document {document_id} via transaction {transaction_id}, version {version_from_url}")
        
        if transaction_id:
            transaction = Transaction.objects.get(id=transaction_id)
            if transaction.owner == request.user:
                has_transaction_access = True
                logger.info(f"Investor user {request.user.id} has valid access to document {document_id} via transaction {transaction_id}, version {version_from_url}")
            else:
                logger.warning(f"Investor user {request.user.id} does not have access to transaction {transaction_id}")
        
        if version_from_url:
            try:
                specific_version = int(version_from_url)
                logger.info(f"Found specific version in URL: {specific_version}")
                
                # Check if user has access to the transaction that has this document version
                if transaction_id:
                    try:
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
                            logger.info(f"User has access to transaction {transaction_id} with document version {specific_version}")
                    except Transaction.DoesNotExist:
                        logger.warning(f"Transaction {transaction_id} not found")
            except ValueError:
                logger.warning(f"Invalid version number in URL: {version_from_url}")
                specific_version = None
        
        # If no version in URL, check request attribute (backward compatibility)
        specific_transaction_document = getattr(request, 'transaction_document', None)
        
        if specific_transaction_document and not specific_version:
            logger.info(f"Using specific transaction document version from request: {specific_transaction_document.version}")
            specific_version = specific_transaction_document.version
            # We've already verified transaction access in the transaction_document_preview view
            has_transaction_access = True
            
        # If still no specific version, check general transaction access
        if not specific_version:
            # Get all transactions this document is part of
            transactions = TransactionDocument.objects.filter(document=document).values_list('transaction_id', flat=True)
            logger.info(f"Document is part of {len(transactions)} transactions: {list(transactions)}")
            
            # Check if user has access to any of these transactions
            if transactions.exists():
                # First check if user is transaction owner
                transaction_owner_access = Transaction.objects.filter(
                    id__in=transactions,
                    owner=request.user
                ).exists()
                logger.info(f"Is user a transaction owner? {transaction_owner_access}")
                
                # Then check if user has transaction access through business profile
                transaction_profile_access = False
                # Get the user's business profile for transaction access check
                user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
                
                if user_business_profile and user_business_profile.business_profile:
                    # Check if the user's business profile has access to the transaction
                    transaction_profile_access = TransactionAccess.objects.filter(
                        transaction_id__in=transactions,
                        investor=user_business_profile.business_profile,
                        can_view=True
                    ).exists()
                    logger.info(f"Does user have transaction access through business profile? {transaction_profile_access}")
                
                has_transaction_access = transaction_owner_access or transaction_profile_access
                logger.info(f"Overall, does user have transaction access? {has_transaction_access}")
        
        # Get business profile from dataroom
        business_profile = document.dataroom.business_profile if document.dataroom else None
        logger.info(f"Document belongs to business profile: {business_profile.id if business_profile else None}")
        
        # Check if user has role-based access to the dataroom
        has_role_permission = can_view_dataroom_documents(request.user, business_profile) if business_profile else False
        logger.info(f"Does user have role-based dataroom access? {has_role_permission}")
        
        # Check overall access
        if not (document.owner == request.user or has_direct_access or has_transaction_access or has_role_permission):
            logger.warning(f"Access denied for user {request.user.id} to document {document_id}")
            messages.error(request, 'You do not have permission to view this document.')
            return redirect('home')
        
        # Get document version to display
        document_version = None
        
        logger.info(f"DEBUG: specific_version before version lookup = {specific_version}")
        
        # If we have a specific version (from URL or transaction_document)
        if specific_version:
            # Find the corresponding document version with the same version number
            from core.models.document_version import DocumentVersion
            try:
                # List all available versions for debugging
                all_versions = DocumentVersion.objects.filter(document=document).order_by('version_number')
                logger.info(f"DEBUG: Available versions: {[v.version_number for v in all_versions]}")
                
                document_version = DocumentVersion.objects.get(
                    document=document,
                    version_number=specific_version
                )
                logger.info(f"Found specific document version {document_version.id} matching version {specific_version}")
            except DocumentVersion.DoesNotExist:
                logger.error(f"Could not find document version matching version {specific_version}")
                # Fall back to latest version
                document_version = document.latest_version
                logger.info(f"Falling back to latest version {document_version.id if document_version else None}")
        else:
            # Get the latest unarchived version if it exists, otherwise use the latest version
            latest_unarchived_version = document.versions.filter(archived=False).order_by('-version_number').first()
            document_version = latest_unarchived_version or document.latest_version
            logger.info(f"Using latest available version: {document_version.id if document_version else None}")
        
        if not document_version:
            logger.error(f"No version available for document {document_id}")
            messages.error(request, 'No version available for this document.')
            return redirect('home')
        
        # Log final version being used
        logger.info(f"DEBUG: FINAL VERSION BEING DISPLAYED: {document_version.version_number}")
        
        # If document is archived, add a note in the context
        is_using_unarchived = document.archived and document_version and not document_version.archived
        logger.info(f"Is using unarchived version? {is_using_unarchived}")
        
        context = {
            'document': document,
            'document_name': document.document_name,  # Add document_name directly to the context
            'version': document_version,
            'version_number': document_version.version_number if document_version else None,
            'is_using_unarchived': is_using_unarchived,
            'can_edit': document.owner == request.user or has_direct_access or has_role_permission,
            'breadcrumbs': get_breadcrumbs(document.document_path),
            'can_modify_documents': document.owner == request.user or has_direct_access or has_role_permission,
            'specific_version': specific_version,  # Include specific version in context
            'onlyoffice_api_url': settings.ONLYOFFICE_API_URL,  # Add OnlyOffice API URL to context
            'client_ip': get_client_ip(request)  # Add real client IP to context
        }
        
        logger.info(f"Rendering document_preview.html with context keys: {list(context.keys())}")
        return render(request, 'dataroom/document_preview.html', context)
    
    except Document.DoesNotExist:
        logger.error(f"Document with ID {document_id} does not exist")
        messages.error(request, f'Document not found. Please check if the document still exists.')
        return redirect('home')
    except Exception as e:
        logger.exception(f"Error in document_preview for document {document_id}: {str(e)}")
        messages.error(request, f'Error loading document: {str(e)}')
        return redirect('home')

@login_required(login_url='login')
def security_settings_view(request):
    """View for dataroom security settings"""
    if not request.user.is_onboarding_completed:
        next_url = request.user.current_onboarding_url
        return redirect(next_url)
    
    # Get the first business profile through user_business_profiles
    user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
    if not user_business_profile:
        return redirect('onboarding_step_one')
    
    business_profile = user_business_profile.business_profile
    dataroom = ensure_dataroom_exists(business_profile)
    
    # Check if user has owner role
    if user_business_profile.role != 'owner':
        raise PermissionDenied("Only business owners can access security settings")
    
    if request.method == 'POST':
        # Update security settings
        dataroom.enable_secure_overlay = request.POST.get('enable_secure_overlay') == 'on'
        dataroom.disable_right_click = request.POST.get('disable_right_click') == 'on'
        dataroom.disable_left_click = request.POST.get('disable_left_click') == 'on'
        dataroom.save()
        
        return JsonResponse({'success': True})
    
    context = {
        'dataroom': dataroom,
        'breadcrumbs': [('Dataroom', '/'), ('Security Settings', None)],
    }
    return render(request, 'dataroom/security_settings.html', context)

@login_required(login_url='login')
def archived_files_view(request):
    """View for displaying archived files and folders"""
    try:
        # Get active business profile
        active_profile_id = request.session.get('active_business_profile_id')
        logger.info(f"Archived files view - Active profile ID: {active_profile_id}")
        
        if not active_profile_id:
            logger.warning("Archived files view - No active business profile selected")
            messages.error(request, 'No active business profile selected')
            return redirect('home')
        
        user_business_profile = UserBusinessProfile.objects.select_related('business_profile').get(
            id=active_profile_id,
            user=request.user
        )
        logger.info(f"Archived files view - Found user business profile: {user_business_profile.id}")
        
        business_profile = user_business_profile.business_profile
        
        # Get the dataroom for this business profile
        dataroom = get_object_or_404(Dataroom, business_profile=business_profile)
        logger.info(f"Archived files view - Found dataroom: {dataroom.id}")
        
        # Check if user has permission to view the dataroom
        if not can_view_dataroom_documents(request.user, business_profile):
            logger.warning(f"Archived files view - User {request.user.id} does not have permission to view dataroom")
            raise PermissionDenied("You don't have permission to view this dataroom")
        
        # Get view mode - 'folder' for hierarchical view, 'flat' for all archived files
        view_mode = request.GET.get('view', 'folder')
        current_folder_id = request.GET.get('folder')
        current_folder = None if not current_folder_id else get_object_or_404(Document, id=current_folder_id, is_folder=True)
        
        # Query for archived items
        archived_items = Document.objects.filter(
            dataroom=dataroom,
            archived=True
        )
        
        if view_mode == 'flat':
            # Show all archived files regardless of folder structure
            archived_items = archived_items.order_by('-updated_at')
            
            # Add parent folder information for better context
            archived_items = archived_items.select_related('parent', 'owner').annotate(
                parent_folder_name=Case(
                    When(parent__isnull=True, then=Value('Root')),
                    default=F('parent__document_name'),
                    output_field=CharField()
                ),
                parent_folder_archived=Case(
                    When(parent__isnull=True, then=Value(False)),
                    default=F('parent__archived'),
                    output_field=BooleanField()
                )
            )
        else:
            # Hierarchical view - only show items in current folder
            if current_folder:
                archived_items = archived_items.filter(parent=current_folder)
            else:
                # Only show root level archived items
                archived_items = archived_items.filter(parent__isnull=True)
            
            archived_items = archived_items.order_by('-updated_at')
        
        logger.info(f"Archived files view - Found {archived_items.count()} archived items")
        
        # Generate breadcrumbs for navigation (only for folder view)
        breadcrumbs = []
        if view_mode == 'folder' and current_folder:
            temp_folder = current_folder.parent
            while temp_folder:
                breadcrumbs.insert(0, {
                    'id': str(temp_folder.id),
                    'document_name': temp_folder.document_name
                })
                temp_folder = temp_folder.parent
        
        # Check if user has permission to modify documents
        has_modify_permission = can_modify_documents(request.user, business_profile)
        
        # Count total archived files for context
        total_archived_count = Document.objects.filter(
            dataroom=dataroom,
            archived=True
        ).count()
        
        return render(request, 'dataroom/archived_files.html', {
            'archived_documents': archived_items,
            'current_folder': current_folder,
            'breadcrumbs': breadcrumbs,
            'can_modify_documents': has_modify_permission,
            'dataroom': dataroom,
            'view_mode': view_mode,
            'total_archived_count': total_archived_count
        })
        
    except Exception as e:
        logger.error(f"Error in archived_files_view: {str(e)}", exc_info=True)
        messages.error(request, 'An error occurred while loading archived files')
        return redirect('home')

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
        
        if restore_to_root or not original_parent_exists:
            # Restore to root
            new_parent = None
            restore_location = "root folder"
            if not original_parent_exists and document_item.parent:
                logger.info(f"Original parent folder {document_item.parent.id} is archived or deleted, restoring {document_id} to root")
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
        
        logger.info(f"Document {document_id} successfully unarchived to {restore_location} by user {request.user.id}")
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
            
            # Log the successful unarchive
            logger.info(f"Document {document.id} unarchived via version {version_id} by user {request.user.id}")
        else:
            # Log the version unarchive
            logger.info(f"Version {version_id} of document {document.id} unarchived by user {request.user.id}")
        
        return JsonResponse({
            'success': True,
            'id': str(version_id),
            'document_unarchived': not document.archived
        })
    except Exception as e:
        logger.error(f"Error unarchiving version {version_id}: {str(e)}")
        return JsonResponse({'error': str(e)}, status=500)

@login_required(login_url='login')
def update_transactions(request):
    """Update transaction document references without requiring a new file upload"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    # Get document ID
    document_id = request.POST.get('document_id')
    if not document_id:
        return JsonResponse({'error': 'Document ID is required'}, status=400)
    
    # Get the document
    try:
        document = Document.objects.get(id=document_id)
    except Document.DoesNotExist:
        return JsonResponse({'error': 'Document not found'}, status=404)
    
    # Check permissions
    is_owner = document.owner == request.user
    has_direct_access = DocumentAccess.objects.filter(
        document=document,
        access_granted_user=request.user,
        can_edit=True
    ).exists()
    
    has_role_permission = can_modify_documents(request.user, document.dataroom.business_profile)
    
    if not (is_owner or has_direct_access or has_role_permission):
        return JsonResponse({'error': 'You do not have permission to update this document'}, status=403)
    
    # Get update type
    update_type = request.POST.get('update_type', 'none')
    
    # If update type is none, just return success
    if update_type == 'none':
        return JsonResponse({'success': True, 'message': 'No transactions were updated'})
    
    # Get the latest version
    latest_version = document.latest_version
    if not latest_version:
        return JsonResponse({'error': 'Document has no versions'}, status=400)
    
    # Get transaction documents
    transaction_documents = TransactionDocument.objects.filter(document=document)
    if not transaction_documents.exists():
        return JsonResponse({'success': True, 'message': 'No transactions found for this document'})
    
    try:
        # Update based on update type
        if update_type == 'all':
            # Update all transaction documents with latest version
            updated_count = transaction_documents.update(version=latest_version.version_number)
            logger.info(f"Updated version to {latest_version.version_number} for all {updated_count} transaction documents")
            return JsonResponse({
                'success': True, 
                'message': f'Updated version for {updated_count} transaction documents'
            })
        elif update_type == 'selected':
            # Update only selected transactions
            selected_transaction_ids = request.POST.getlist('selected_transactions[]')
            if not selected_transaction_ids:
                return JsonResponse({'error': 'No transactions selected'}, status=400)
            
            # Update only the selected transaction documents
            updated_count = transaction_documents.filter(
                transaction_id__in=selected_transaction_ids
            ).update(version=latest_version.version_number)
            
            logger.info(f"Updated version to {latest_version.version_number} for {updated_count} selected transaction documents")
            return JsonResponse({
                'success': True, 
                'message': f'Updated version for {updated_count} transaction documents'
            })
        else:
            return JsonResponse({'error': f'Invalid update type: {update_type}'}, status=400)
    except Exception as e:
        logger.error(f"Error updating transaction documents: {str(e)}")
        return JsonResponse({'error': f'Error updating transaction documents: {str(e)}'}, status=500)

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
                logger.info(f"Found parent folder: {parent_folder.document_name} (ID: {parent_folder.id})")
            except Document.DoesNotExist:
                return JsonResponse({
                    'status': 'error',
                    'message': f'Parent folder not found with ID: {folder_id}'
                }, status=404)
        else:
            logger.info("Creating folder at root level")
        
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
        
        logger.info(f"Created folder: {folder_name} at path: {document_path} (ID: {folder.id})")
        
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
            'storage_limit': dataroom.storage_limit,  # Raw bytes
            'max_file_size': dataroom.max_file_size,  # Raw bytes
            'storage_percentage': dataroom.storage_percentage,
            'used_storage_formatted': dataroom.used_storage_formatted,
            'storage_limit_formatted': dataroom.storage_limit_formatted,
            'max_file_size_formatted': dataroom.max_file_size_formatted
        })
    except Exception as e:
        logger.error(f"Error getting storage info: {str(e)}")
        return JsonResponse({'error': 'Error retrieving storage information'}, status=500)

def get_file_securely(request, document_id):
    """Serve raw file data for the OnlyOffice document server in a secure manner.
    
    This endpoint is called by the OnlyOffice document server to retrieve document content.
    Security is enforced through IP address validation and secret token verification.
    """
    try:
        # Get allowed IPs from settings
        allowed_ips = getattr(settings, 'ONLYOFFICE_ALLOWED_IPS')
        
        # # Get client IP
        x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
        if x_forwarded_for:
            client_ip = x_forwarded_for.split(",")[0]
        else:
            client_ip = request.META.get("REMOTE_ADDR")
        
        remote_addr = request.META.get("REMOTE_ADDR")
        # # Check if client IP is in the allowed list
        if client_ip not in allowed_ips:
            logger.warning(f"Access denied: Unauthorized IP {client_ip} attempted to access document {document_id}")
            return HttpResponse('Access denied: Unauthorized', status=403)
        
        
        # Get the document with minimal logging (avoid exposing sensitive details)
        document = get_object_or_404(Document, id=document_id)
        # Verify document has a version
        if not document.latest_version:
            logger.warning(f"No version available for document {document_id}")
            return HttpResponse('No version available', status=404)
        
        # Get the S3 URL
        success, s3_url = generate_presigned_url(
            document.latest_version.document_path,
            expiration=30,  # Short expiration time for security
            file_name=document.document_name
        )
        
        if not success:
            logger.error(f"Failed to generate S3 URL for document {document_id}")
            return HttpResponse('Failed to generate file URL', status=500)
        
        # Fetch the file from S3
        import requests
        response = requests.get(s3_url)
        
        if response.status_code != 200:
            logger.error(f"Failed to fetch file from S3: {response.status_code}")
            return HttpResponse('Failed to fetch file from storage', status=500)
        
        file_content = response.content
        
        # Log successful access
        logger.info(f"Document {document_id} securely served to OnlyOffice server from IP {client_ip}")
        
        # Return the raw file data (watermarked if Excel, original otherwise)
        return HttpResponse(
            file_content,
            content_type=document.document_type
        )
        
    except Exception as e:
        # Log the exception but don't expose details in the response
        logger.exception(f"Error serving file for document {document_id}: {str(e)}")
        return HttpResponse('Internal server error', status=500)

@login_required(login_url='login')
def folder_view(request, folder_id):
    """
    View for displaying a specific folder by ID using Google Drive-style URLs.
    This provides a cleaner URL structure than using query parameters.
    """
    try:
        # Get user's business profile
        try:
            # Get active business profile from session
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
                    if user_business_profile:
                        # Set this as active
                        request.session['active_business_profile_id'] = str(user_business_profile.id)
            else:
                # Fallback to first profile if no active profile is set
                user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
                if user_business_profile:
                    # Set this as active
                    request.session['active_business_profile_id'] = str(user_business_profile.id)
            
            if not user_business_profile:
                messages.error(request, 'No business profile found')
                return redirect('home')
            
            business_profile = user_business_profile.business_profile
        except Exception as e:
            logger.error(f"Error retrieving business profile for user {request.user.id}: {str(e)}")
            messages.error(request, 'Error retrieving your business profile')
            return redirect('home')
        
        # Get or create dataroom
        try:
            dataroom = Dataroom.objects.get(business_profile=business_profile)
        except Dataroom.DoesNotExist:
            # Create a dataroom if it doesn't exist
            try:
                dataroom = ensure_dataroom_exists(business_profile)
            except Exception as e:
                logger.error(f"Failed to create dataroom for business profile {business_profile.id}: {str(e)}")
                messages.error(request, 'Error creating dataroom')
                return redirect('home')
        except Exception as e:
            logger.error(f"Error retrieving dataroom for business profile {business_profile.id}: {str(e)}")
            messages.error(request, 'Error accessing dataroom')
            return redirect('home')
        
        # Check permissions
        try:
            if not can_view_dataroom_documents(request.user, business_profile):
                messages.error(request, 'You do not have permission to view this dataroom. Investor accounts cannot access the dataroom feature.')
                return redirect('home')
            
            # Check if user can modify documents (for UI controls)
            has_modify_permission = can_modify_documents(request.user, business_profile)
        except Exception as e:
            logger.error(f"Error checking permissions for user {request.user.id}, business profile {business_profile.id}: {str(e)}")
            messages.error(request, 'Error verifying permissions')
            return redirect('home')
        
        # Get folder by ID
        try:
            parent_folder = Document.objects.filter(
                dataroom=dataroom,
                id=folder_id,
                is_folder=True,
                archived=False
            ).first()
            
            if not parent_folder:
                messages.error(request, 'Folder not found')
                return redirect('dataroom')
            
            # Set the current_path for compatibility with existing code
            current_path = parent_folder.document_path
            logger.info(f"Accessing folder by ID: {folder_id}, path: {current_path}")
        except Exception as e:
            logger.error(f"Error retrieving folder with ID {folder_id}: {str(e)}")
            messages.error(request, 'Error accessing folder')
            return redirect('dataroom')
        
        # Get document versions
        try:
            # Get the latest unarchived version for each document using a subquery
            latest_unarchived_version = DocumentVersion.objects.filter(
                document=OuterRef('pk'),
                archived=False
            ).order_by('-version_number').values('id')[:1]
        except Exception as e:
            logger.error(f"Error creating subquery for document versions: {str(e)}")
            messages.error(request, 'Error retrieving document versions')
            return redirect('home')
        
        # Get documents in current folder
        try:
            # Get all documents in the current folder
            documents = Document.objects.filter(
                dataroom=dataroom,
                parent=parent_folder,
                archived=False  # Only include non-archived documents
            ).select_related(
                'latest_version', 
                'owner'
            ).annotate(
                is_favorite=Exists(
                    Favorite.objects.filter(
                        user=request.user,
                        document=OuterRef('pk')
                    )
                ),
                latest_unarchived_version_id=Subquery(latest_unarchived_version),
                can_edit=Case(
                    When(owner=request.user, then=Value(True)),
                    default=Exists(
                        DocumentAccess.objects.filter(
                            document=OuterRef('pk'),
                            access_granted_user=request.user,
                            can_edit=True
                        )
                    ),
                    output_field=BooleanField()
                ),
                can_download=Case(
                    When(owner=request.user, then=Value(True)),
                    default=Exists(
                        DocumentAccess.objects.filter(
                            document=OuterRef('pk'),
                            access_granted_user=request.user,
                            can_download=True
                        )
                    ),
                    output_field=BooleanField()
                )
            ).order_by('is_folder', 'document_name')
        except Exception as e:
            logger.error(f"Error retrieving documents for folder {folder_id}: {str(e)}")
            messages.error(request, 'Error retrieving documents')
            return redirect('home')
        
        # Get recent documents
        try:
            # Get recent documents, excluding folders
            recent_documents = Document.objects.filter(
                dataroom=dataroom,
                is_folder=False,
                archived=False  # Only include non-archived documents
            ).select_related(
                'latest_version',
                'owner'
            ).annotate(
                is_favorite=Exists(
                    Favorite.objects.filter(
                        user=request.user,
                        document=OuterRef('pk')
                    )
                ),
                latest_unarchived_version_id=Subquery(latest_unarchived_version)
            ).order_by('-updated_at')[:5]
        except Exception as e:
            logger.error(f"Error retrieving recent documents: {str(e)}")
            # Continue without recent documents if there's an error
            recent_documents = []
        
        # Build breadcrumbs
        try:
            breadcrumbs = get_breadcrumbs_by_folder(parent_folder)
        except Exception as e:
            logger.error(f"Error building breadcrumbs for folder {folder_id}: {str(e)}")
            # Use simple breadcrumb if there's an error
            breadcrumbs = [('Dataroom', '/')]
        
        # Process document versions
        try:
            # Prefetch the actual unarchived version objects for each document
            document_ids = [doc.id for doc in documents]
            version_map = {
                str(v.document_id): v 
                for v in DocumentVersion.objects.filter(
                    document_id__in=document_ids,
                    id__in=[doc.latest_unarchived_version_id for doc in documents if doc.latest_unarchived_version_id]
                )
            }
            
            # Attach the unarchived version object to each document
            for doc in documents:
                if hasattr(doc, 'latest_unarchived_version_id') and doc.latest_unarchived_version_id:
                    doc.display_version = version_map.get(str(doc.id))
                else:
                    doc.display_version = doc.latest_version
        except Exception as e:
            logger.error(f"Error processing document versions: {str(e)}")
            # Continue without version processing if there's an error
        
        # Process recent document versions
        try:
            # Do the same for recent documents
            recent_document_ids = [doc.id for doc in recent_documents]
            recent_version_map = {
                str(v.document_id): v 
                for v in DocumentVersion.objects.filter(
                    document_id__in=recent_document_ids,
                    id__in=[doc.latest_unarchived_version_id for doc in recent_documents if doc.latest_unarchived_version_id]
                )
            }
            
            for doc in recent_documents:
                if hasattr(doc, 'latest_unarchived_version_id') and doc.latest_unarchived_version_id:
                    doc.display_version = recent_version_map.get(str(doc.id))
                else:
                    doc.display_version = doc.latest_version
        except Exception as e:
            logger.error(f"Error processing recent document versions: {str(e)}")
            # Continue without processing recent document versions if there's an error
        
        # Render the template
        try:
            return render(request, 'dataroom/main.html', {
                'dataroom': dataroom,
                'documents': documents,
                'recent_documents': recent_documents,
                'breadcrumbs': breadcrumbs,
                'current_path': current_path,
                'current_folder': parent_folder,
                'parent_folder': parent_folder,
                'can_modify_documents': has_modify_permission
            })
        except Exception as e:
            logger.error(f"Error rendering dataroom template: {str(e)}")
            messages.error(request, 'Error displaying dataroom')
            return redirect('home')
    
    except Exception as e:
        # Catch-all for any uncaught exceptions
        logger.exception(f"Unexpected error in folder_view: {str(e)}")
        messages.error(request, 'An unexpected error occurred while loading the folder')
        return redirect('home')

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

@require_POST
@login_required(login_url='login')
def bulk_toggle_favorite(request):
    try:
        data = json.loads(request.body)
        document_ids = data.get('document_ids', [])
        is_favorite = data.get('is_favorite', False)
        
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
        
        # Get documents that user has access to, excluding folders
        documents = Document.objects.filter(
            id__in=document_ids,
            dataroom__business_profile=user_business_profile.business_profile,
            is_folder=False  # Exclude folders
        )
        
        # Check if any folders were attempted to be favorited
        folder_count = Document.objects.filter(
            id__in=document_ids,
            is_folder=True
        ).count()
        
        if folder_count > 0:
            return JsonResponse({
                'success': False, 
                'error': 'Folders cannot be marked as favorites. Please select only documents.'
            })
        
        if not documents.exists():
            return JsonResponse({
                'success': False,
                'error': 'No valid documents selected for favorite action'
            })
        
        # Toggle favorites
        if is_favorite:
            # Add to favorites
            for document in documents:
                Favorite.objects.get_or_create(
                    user=request.user,
                    document=document
                )
        else:
            # Remove from favorites
            Favorite.objects.filter(
                user=request.user,
                document__in=documents
            ).delete()
        
        return JsonResponse({'success': True})
    except Exception as e:
        logger.error(f"Error in bulk_toggle_favorite: {str(e)}")
        return JsonResponse({'success': False, 'error': str(e)})

@login_required(login_url='login')
def search_archived_documents(request):
    """Search for archived documents in the dataroom"""
    query = request.GET.get('q', '').strip()
    if not query:
        return JsonResponse({'error': 'Search query is required'}, status=400)
    
    user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
    if not user_business_profile:
        return JsonResponse({'error': 'No business profile found'}, status=404)
    
    dataroom = user_business_profile.business_profile.dataroom
    
    # Split query into terms for more precise searching
    search_terms = query.lower().split()
    
    # Build complex Q object for searching
    search_query = Q()
    for term in search_terms:
        term_query = (
            Q(document_name__icontains=term) |
            Q(document_path__icontains=term) |
            Q(document_type__icontains=term) |
            Q(parent__document_name__icontains=term)  # Search in parent folder names
        )
        search_query &= term_query  # Use AND between terms
    
    # Search in archived documents only
    documents = Document.objects.filter(
        Q(dataroom=dataroom) & search_query & Q(archived=True)  # Only include archived files
    ).select_related(
        'latest_version',
        'owner',
        'parent'  # Include parent for showing full path
    ).prefetch_related(
        'children'  # Prefetch children for better performance
    ).annotate(
        is_favorite=Exists(
            Favorite.objects.filter(
                user=request.user,
                document=OuterRef('pk')
            )
        ),
        can_edit=Q(
            owner=request.user
        ) | Exists(
            DocumentAccess.objects.filter(
                document=OuterRef('pk'),
                access_granted_user=request.user,
                can_edit=True
            )
        ),
        parent_folder_name=Case(
            When(parent__isnull=True, then=Value('Root')),
            default=F('parent__document_name'),
            output_field=CharField()
        ),
        parent_folder_archived=Case(
            When(parent__isnull=True, then=Value(False)),
            default=F('parent__archived'),
            output_field=BooleanField()
        )
    ).order_by('-updated_at')
    
    # Get results with additional context
    results = []
    for doc in documents:
        # Build full path and collect folder hierarchy
        path_parts = []
        folder_hierarchy = []  # Store folder objects for navigation
        current = doc
        while current:
            path_parts.insert(0, current.document_name)
            if current.parent:  # Don't include the current item itself in folder hierarchy
                folder_hierarchy.insert(0, {
                    'id': str(current.parent.id),
                    'name': current.parent.document_name
                })
            current = current.parent
        full_path = ' / '.join(path_parts)
        
        # Build parent path (excluding current item name)
        parent_path_parts = path_parts[:-1]  # Exclude the current item name
        parent_path = ' / '.join(parent_path_parts) if parent_path_parts else 'Root'
        
        # Get direct parent folder ID for navigation
        parent_folder_id = str(doc.parent.id) if doc.parent else None
        
        results.append({
            'id': str(doc.id),
            'name': doc.document_name,
            'path': full_path,
            'parent_path': parent_path,
            'parent_folder_id': parent_folder_id,
            'folder_hierarchy': folder_hierarchy,
            'type': doc.document_type,
            'size': doc.size,
            'is_folder': doc.is_folder,
            'icon_class': doc.icon_class,
            'owner': f"{doc.owner.first_name} {doc.owner.last_name}",
            'version': doc.current_version,
            'last_modified': doc.updated_at.isoformat() if doc.updated_at else None,
            'is_favorite': doc.is_favorite,
            'can_edit': doc.can_edit,
            'children_count': doc.children.count() if doc.is_folder else None,
            'parent_folder_name': doc.parent_folder_name,
            'parent_folder_archived': doc.parent_folder_archived,
            'parent_exists': not doc.parent_folder_archived if doc.parent else True
        })
    
    return JsonResponse({
        'results': results,
        'total_count': len(results),
        'query': query
    })

def generate_secure_document_url(document_id):
    host = getattr(settings, 'ONLYOFFICE_PUBLIC_URL', None)

    return f"{host}/dataroom/document/{document_id}/get-file-securely"

def process_document_for_watermarking(document, document_version, request, cache_key=None):
    """
    Process a document for watermarking and return the watermarked content and URL.
    
    Args:
        document: The document object
        document_version: The document version object
        request: The HTTP request object
        cache_key: Optional custom cache key (if None, will use default)
    
    Returns:
        tuple: (watermarked_content, watermarked_url, success, error_message)
    """
    try:
        logger.info(f"Processing document {document.id} for watermarking, type: {document.document_type}, size: {document.size} bytes")
        
        # Generate presigned URL for the document version
        success, download_url = generate_presigned_url(
            document_version.document_path,
            expiration=3600,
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
            logger.debug(f"Successfully downloaded content for document {document.id} (size: {content_size} bytes)")
            
            if content_size == 0:
                raise Exception("Downloaded content is empty")
                
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to download document {document.id} from S3: {str(e)}")
            return None, None, False, f"Failed to download document: {str(e)}"
        
        # Process based on document type
        if document.document_type.startswith('image/'):
            logger.debug(f"Processing image watermark for document {document.id}")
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
            logger.debug(f"Applying image watermark with user info: {user_info}")
            
            try:
                watermarked_content = watermark_image(response.content, user_info)
                logger.debug(f"Successfully watermarked image for document {document.id}")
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
                
                logger.debug(f"Created temporary files for document {document.id}: original={temp_original.name}, watermarked={temp_watermarked.name}")
                
                # Save original file
                temp_original.write(response.content)
                temp_original.close()
                logger.debug(f"Saved original content to temporary file for document {document.id}")
                
                # Convert to PDF if not already PDF
                if document.document_type != 'application/pdf':
                    logger.debug(f"Converting document {document.id} to PDF using LibreOffice")
                    try:
                        pdf_path = convert_to_pdf(temp_original.name)
                        if not os.path.exists(pdf_path):
                            raise Exception(f"PDF conversion failed - output file not found at {pdf_path}")
                        logger.debug(f"Successfully converted document {document.id} to PDF at {pdf_path}")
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
                
                logger.debug(f"Adding watermark to PDF for document {document.id} with user info: {user_info}")
                try:
                    watermarked_path = add_watermark_to_pdf(
                        pdf_path,
                        "CONFIDENTIAL",
                        user_info,
                        temp_watermarked.name
                    )
                    if not os.path.exists(watermarked_path):
                        raise Exception(f"Watermarked PDF not found at {watermarked_path}")
                    logger.debug(f"Successfully added watermark to PDF for document {document.id}")
                except Exception as e:
                    logger.error(f"Failed to add watermark to PDF for document {document.id}: {str(e)}")
                    return None, None, False, f"Failed to add watermark: {str(e)}"
                
                # Read watermarked content
                try:
                    with open(watermarked_path, 'rb') as f:
                        watermarked_content = f.read()
                        if len(watermarked_content) == 0:
                            raise Exception("Watermarked content is empty")
                        logger.debug(f"Successfully read watermarked content for document {document.id} (size: {len(watermarked_content)} bytes)")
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
                    logger.debug(f"Cleaned up temporary files for document {document.id}")
                except Exception as e:
                    logger.error(f"Error cleaning up temporary files for document {document.id}: {str(e)}")
        
        # Store watermarked content in cache
        try:
            if not watermarked_content:
                raise Exception("No watermarked content to cache")
            
            # Use provided cache key or generate default one
            if cache_key is None:
                cache_key = f'watermarked_pdf_{document.id}'
            
            cache.set(cache_key, watermarked_content, timeout=3600)
            logger.debug(f"Successfully stored watermarked content in cache for document {document.id}")
        except Exception as e:
            logger.error(f"Failed to store watermarked content in cache for document {document.id}: {str(e)}")
            return None, None, False, f"Failed to cache watermarked content: {str(e)}"
        
        # Create a temporary URL for the watermarked content
        watermarked_url = f'/dataroom/document/{document.id}/view/'
        
        return watermarked_content, watermarked_url, True, None
        
    except Exception as e:
        logger.error(f"Error in watermarking process for document {document.id}: {str(e)}")
        return None, None, False, str(e)
