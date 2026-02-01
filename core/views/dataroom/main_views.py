"""
Main page views for dataroom functionality.
These views handle rendering HTML pages for the dataroom interface.
"""
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.db.models import Q, Exists, OuterRef, Case, When, Value, BooleanField, Subquery, F, CharField
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.contrib import messages
from django.utils import timezone
from django.conf import settings
from django.contrib.contenttypes.models import ContentType
import logging

from core.models import Dataroom, Document, DocumentVersion, DocumentAccess, Favorite
from core.models.user_business_profile import UserBusinessProfile
from core.models.transaction.transaction_document import TransactionDocument
from core.models.transaction.transaction_access import TransactionAccess
from core.models.transaction.transaction import Transaction
from core.permissions import can_modify_documents, can_view_dataroom_documents
from auditlog.models import LogEntry
from core.utils.profile_utils import get_active_business_profile
from core.utils.ip_utils import get_client_ip
from .helpers import (
    get_document_transaction_links,
    ensure_dataroom_exists,
    get_breadcrumbs,
    get_breadcrumbs_by_folder
)

logger = logging.getLogger(__name__)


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
        
        # Prepare AI Organise selector data
        try:
            ai_funding_options = [
                {"value": value, "label": label}
                for value, label in Transaction.TRANSACTION_TYPE_CHOICES
            ]
        except Exception:
            ai_funding_options = []

        default_funding = (
            business_profile.transactions.filter(status='ACTIVE')
            .order_by('-created_at')
            .values_list('transaction_type', flat=True)
            .first()
        ) or (Transaction.TRANSACTION_TYPE_CHOICES[0][0] if Transaction.TRANSACTION_TYPE_CHOICES else 'EQUITY')

        ai_stage_value = getattr(business_profile, 'business_segment', 'seed')
        try:
            ai_stage_label = business_profile.get_business_segment_display()
        except Exception:
            ai_stage_label = ai_stage_value.title() if isinstance(ai_stage_value, str) else 'Stage'
        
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
                'can_modify_documents': has_modify_permission,
                'ai_funding_options': ai_funding_options,
                'ai_stage_value': ai_stage_value,
                'ai_stage_label': ai_stage_label,
                'ai_default_funding': default_funding,
                # For AI Organize create transaction modal
                'transaction_type_choices': Transaction.TRANSACTION_TYPE_CHOICES,
                'currency_choices': Transaction.CURRENCY_CHOICES,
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
        
        # Prepare AI Organise selector data
        try:
            ai_funding_options = [
                {"value": value, "label": label}
                for value, label in Transaction.TRANSACTION_TYPE_CHOICES
            ]
        except Exception:
            ai_funding_options = []

        default_funding = (
            business_profile.transactions.filter(status='ACTIVE')
            .order_by('-created_at')
            .values_list('transaction_type', flat=True)
            .first()
        ) or (Transaction.TRANSACTION_TYPE_CHOICES[0][0] if Transaction.TRANSACTION_TYPE_CHOICES else 'EQUITY')

        ai_stage_value = getattr(business_profile, 'business_segment', 'seed')
        try:
            ai_stage_label = business_profile.get_business_segment_display()
        except Exception:
            ai_stage_label = ai_stage_value.title() if isinstance(ai_stage_value, str) else 'Stage'
        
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
                'can_modify_documents': has_modify_permission,
                'ai_funding_options': ai_funding_options,
                'ai_stage_value': ai_stage_value,
                'ai_stage_label': ai_stage_label,
                'ai_default_funding': default_funding,
                # For AI Organize create transaction modal
                'transaction_type_choices': Transaction.TRANSACTION_TYPE_CHOICES,
                'currency_choices': Transaction.CURRENCY_CHOICES,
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


@login_required(login_url='login')
def document_preview(request, document_id):
    """Preview a document"""
    try:
        document = get_object_or_404(Document, id=document_id)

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
                        
        if version_from_url:
            try:
                specific_version = int(version_from_url)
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
                    except Transaction.DoesNotExist:
                        logger.warning(f"Transaction {transaction_id} not found")
            except ValueError:
                logger.warning(f"Invalid version number in URL: {version_from_url}")
                specific_version = None
        
        # If no version in URL, check request attribute (backward compatibility)
        specific_transaction_document = getattr(request, 'transaction_document', None)
        
        if specific_transaction_document and not specific_version:
            specific_version = specific_transaction_document.version
            # We've already verified transaction access in the transaction_document_preview view
            has_transaction_access = True
            
        # If still no specific version, check general transaction access
        if not specific_version:
            # Get all transactions this document is part of
            transactions = TransactionDocument.objects.filter(document=document).values_list('transaction_id', flat=True)
            
            # Check if user has access to any of these transactions
            if transactions.exists():
                # First check if user is transaction owner
                transaction_owner_access = Transaction.objects.filter(
                    id__in=transactions,
                    owner=request.user
                ).exists()
                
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
                
                has_transaction_access = transaction_owner_access or transaction_profile_access
        
        # Get business profile from dataroom
        business_profile = document.dataroom.business_profile if document.dataroom else None
        
        # Check if user has role-based access to the dataroom
        has_role_permission = can_view_dataroom_documents(request.user, business_profile) if business_profile else False
        
        # Check overall access
        if not (document.owner == request.user or has_direct_access or has_transaction_access or has_role_permission):
            logger.warning(f"Access denied for user {request.user.id} to document {document_id}")
            messages.error(request, 'You do not have permission to view this document.')
            return redirect('home')
        
        # Get document version to display
        document_version = None
        
        # If we have a specific version (from URL or transaction_document)
        if specific_version:
            # Find the corresponding document version with the same version number
            from core.models.document_version import DocumentVersion
            try:
                # List all available versions for debugging
                all_versions = DocumentVersion.objects.filter(document=document).order_by('version_number')
                
                document_version = DocumentVersion.objects.get(
                    document=document,
                    version_number=specific_version
                )
            except DocumentVersion.DoesNotExist:
                logger.error(f"Could not find document version matching version {specific_version}")
                # Fall back to latest version
                document_version = document.latest_version  
        else:
            # Get the latest unarchived version if it exists, otherwise use the latest version
            latest_unarchived_version = document.versions.filter(archived=False).order_by('-version_number').first()
            document_version = latest_unarchived_version or document.latest_version
        
        if not document_version:
            logger.error(f"No version available for document {document_id}")
            messages.error(request, 'No version available for this document.')
            return redirect('home')
        
        # If document is archived, add a note in the context
        is_using_unarchived = document.archived and document_version and not document_version.archived
        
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
def favorites_view(request):
    """View for displaying favorite documents"""
    if not request.user.is_onboarding_completed:
        next_url = request.user.current_onboarding_url
        return redirect(next_url)
    
    # Get active business profile
    user_business_profile = get_active_business_profile(request)
    if not user_business_profile:
        return redirect('onboarding_step_one')
    
    business_profile = user_business_profile.business_profile
    dataroom = ensure_dataroom_exists(business_profile)
    
    # Get favorite documents filtered by business profile
    favorites = Document.objects.filter(
        favorited_by__user=request.user,
        favorited_by__business_profile=business_profile,
        archived=False  # Only include non-archived documents
    ).select_related('latest_version', 'owner').annotate(
        is_favorite=Exists(
            Favorite.objects.filter(
                user=request.user,
                document=OuterRef('pk'),
                business_profile=business_profile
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
        
        if not active_profile_id:
            logger.warning("Archived files view - No active business profile selected")
            messages.error(request, 'No active business profile selected')
            return redirect('home')
        
        user_business_profile = UserBusinessProfile.objects.select_related('business_profile').get(
            id=active_profile_id,
            user=request.user
        )
        
        business_profile = user_business_profile.business_profile
        
        # Get the dataroom for this business profile
        dataroom = get_object_or_404(Dataroom, business_profile=business_profile)
        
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
        
        # If JSON requested, return a flat JSON payload usable by the table
        if request.GET.get('format') == 'json':
            items = archived_items.select_related('owner', 'latest_version')
            archived_data = []
            for doc in items:
                archived_data.append({
                    'id': str(doc.id),
                    'document_name': doc.document_name,
                    'document_type': doc.document_type,
                    'icon_class': getattr(doc, 'icon_class', ''),
                    'size': doc.size or 0,
                    'version': getattr(doc, 'current_version', None) or (doc.latest_version.version_number if doc.latest_version else None) or 1,
                    'last_modified': doc.updated_at.isoformat() if doc.updated_at else None,
                    'is_favorite': Favorite.objects.filter(user=request.user, document=doc).exists()
                })
            return JsonResponse({ 'archived': archived_data })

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

