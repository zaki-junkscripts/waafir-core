from rest_framework import viewsets, permissions, status
from rest_framework.response import Response
from rest_framework.decorators import action
from django.shortcuts import get_object_or_404, render, redirect
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import ListView, CreateView, UpdateView, TemplateView, DetailView
from django.urls import reverse_lazy, reverse
from django.db.models import Count, Sum, Q
from django.utils import timezone
from datetime import timedelta, datetime
from decimal import Decimal
from django.template.loader import render_to_string
from django.core.mail import send_mail
from django.conf import settings
import uuid
from core.models import (
    Transaction, BusinessProfile, Document, TransactionDocument,
    TransactionAccess, DocumentVersion
)
from core.serializers.transaction_serializer import TransactionSerializer
from core.permissions import IsStartupOwner, CanModifyTransactionAttributes
from django.contrib import messages
from django import forms
from rest_framework.renderers import JSONRenderer, TemplateHTMLRenderer
import logging
from ..utils.theme import get_theme_context
from ..permissions import can_modify_transaction_attributes, can_manage_transaction_documents
from django.core.files.storage import default_storage
from ..utils.s3_utils import upload_dataroom_file_to_s3

logger = logging.getLogger(__name__)

class TransactionDashboardView(LoginRequiredMixin, TemplateView):
    template_name = 'transactions/landing.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        
        # Get user's transactions
        transactions = Transaction.objects.filter(startup__owner=user)
        
        # Active transactions count
        context['active_transactions_count'] = transactions.filter(status='ACTIVE').count()
        
        # Total transaction value (in USD)
        total_value = transactions.filter(currency='USD').aggregate(total=Sum('target_size'))['total'] or Decimal('0')
        # Add converted values from other currencies (simplified conversion)
        conversion_rates = {
            'EUR': Decimal('1.1'),
            'GBP': Decimal('1.27'),
            'AED': Decimal('0.27')
        }  # Example rates
        for currency, rate in conversion_rates.items():
            currency_total = transactions.filter(currency=currency).aggregate(total=Sum('target_size'))['total'] or Decimal('0')
            total_value += currency_total * rate
        context['total_transaction_value'] = total_value
        
        # Upcoming closings (next 30 days)
        thirty_days = timezone.now().date() + timedelta(days=30)
        context['upcoming_closings_count'] = transactions.filter(
            status='ACTIVE',
            target_closing_date__lte=thirty_days,
            target_closing_date__gte=timezone.now().date()
        ).count()
        
        # Recent transactions
        context['recent_transactions'] = transactions.order_by('-created_at')[:5]
        
        # Transaction types distribution
        type_counts = transactions.values('transaction_type').annotate(count=Count('id'))
        transaction_types = {}
        for item in type_counts:
            if item['transaction_type'] == 'OTHER':
                # Group custom types
                custom_types = transactions.filter(transaction_type='OTHER').values('custom_transaction_type').annotate(count=Count('id'))
                for custom in custom_types:
                    if custom['custom_transaction_type']:
                        transaction_types[custom['custom_transaction_type']] = custom['count']
            else:
                type_display = dict(Transaction.TRANSACTION_TYPE_CHOICES)[item['transaction_type']]
                transaction_types[type_display] = item['count']
        context['transaction_types'] = transaction_types
        
        return context

class TransactionViewSet(viewsets.ModelViewSet):
    serializer_class = TransactionSerializer
    permission_classes = [permissions.IsAuthenticated, IsStartupOwner]
    template_name = 'transactions/form.html'
    list_template_name = 'transactions/list.html'
    renderer_classes = [JSONRenderer, TemplateHTMLRenderer]
    
    def get_queryset(self):
        """
        Filter transactions based on user's startup ownership
        """
        user = self.request.user
        queryset = Transaction.objects.filter(startup__owner=user).order_by('-created_at')
        logger.info(f"Found {queryset.count()} transactions for user {user.email}")
        return queryset.select_related('startup')  # Add select_related to optimize query
    
    def get_renderer_context(self):
        context = super().get_renderer_context()
        if isinstance(self.request.accepted_renderer, TemplateHTMLRenderer):
            context['page_title'] = 'Transactions'
            context['menu_active'] = 'transactions'
        return context
    
    def perform_create(self, serializer):
        startup_id = self.request.data.get('startup')
        startup = get_object_or_404(BusinessProfile, id=startup_id, owner=self.request.user)
        serializer.save(owner=self.request.user, startup=startup)
    
    def list(self, request, *args, **kwargs):
        if isinstance(request.accepted_renderer, TemplateHTMLRenderer):
            transactions = self.get_queryset()
            # Debug printing
            print(f"\nDEBUG: User email: {request.user.email}")
            print(f"DEBUG: Number of transactions found: {transactions.count()}")
            print("DEBUG: Transactions:")
            for transaction in transactions:
                print(f"DEBUG: Transaction {transaction.id}: Startup={transaction.startup.company_name if transaction.startup else 'None'}, "
                      f"Type={transaction.get_transaction_type_display()}, Status={transaction.get_status_display()}")
            
            context = {
                'transactions': transactions,
                'page_title': 'Transactions',
                'menu_active': 'transactions'
            }
            print(f"DEBUG: Context being passed to template: {context}")
            return render(request, self.list_template_name, context)
        return super().list(request, *args, **kwargs)
    
    def create(self, request, *args, **kwargs):
        if isinstance(request.accepted_renderer, TemplateHTMLRenderer):
            form = TransactionForm(request.POST or None, user=request.user)
            if request.method == 'POST' and form.is_valid():
                transaction = form.save(commit=False)
                transaction.owner = request.user
                transaction.save()
                messages.success(request, 'Transaction created successfully.')
                return redirect('transaction-list')
            return render(request, self.template_name, {
                'form': form,
                'page_title': 'Create Transaction',
                'menu_active': 'transactions'
            })
        return super().create(request, *args, **kwargs)
    
    def update(self, request, *args, **kwargs):
        if isinstance(request.accepted_renderer, TemplateHTMLRenderer):
            try:
                transaction = self.get_object()
                
                # Check if user can modify transaction attributes (owner or admin)
                has_permission = (
                    transaction.owner == request.user or
                    can_modify_transaction_attributes(request.user, transaction.startup)
                )
                
                if not has_permission:
                    messages.error(request, 'You do not have permission to edit transaction attributes. Only owners and admins can modify transaction details.')
                    return redirect('transaction-detail', pk=transaction.id)
                
                form = TransactionForm(request.POST or None, instance=transaction, user=request.user)
                if request.method == 'POST':
                    if form.is_valid():
                        form.save()
                        messages.success(request, 'Transaction updated successfully.')
                        return redirect('transaction-list')
                    else:
                        messages.error(request, 'Please correct the errors below.')
                
                return render(request, self.template_name, {
                    'form': form,
                    'page_title': 'Edit Transaction',
                    'menu_active': 'transactions'
                })
            except Exception as e:
                logger.error(f"Error updating transaction: {str(e)}")
                messages.error(request, 'An error occurred while updating the transaction.')
                return redirect('transaction-list')
        return super().update(request, *args, **kwargs)
    
    @action(detail=True, methods=['post'])
    def activate(self, request, pk=None):
        transaction = self.get_object()
        transaction.status = 'ACTIVE'
        transaction.save()
        if isinstance(request.accepted_renderer, TemplateHTMLRenderer):
            messages.success(request, 'Transaction activated successfully.')
            return redirect('transaction-list')
        return Response({'status': 'transaction activated'})
    
    @action(detail=True, methods=['post'])
    def deactivate(self, request, pk=None):
        transaction = self.get_object()
        transaction.status = 'ARCHIVED'
        transaction.save()
        if isinstance(request.accepted_renderer, TemplateHTMLRenderer):
            messages.success(request, 'Transaction deactivated successfully.')
            return redirect('transaction-list')
        return Response({'status': 'transaction deactivated'})

    @action(detail=True, methods=['post'])
    def add_documents(self, request, pk=None):
        """Add documents from general dataroom to transaction dataroom"""
        transaction = self.get_object()
        
        # Check if user can manage transaction documents (owners, admins, editors)
        if not (transaction.owner == request.user or can_manage_transaction_documents(request.user, transaction.startup)):
            if isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, 'You do not have permission to add documents to this transaction.')
                return redirect('transaction-detail', pk=transaction.pk)
            return Response({'error': 'Permission denied'}, status=status.HTTP_403_FORBIDDEN)
            
        document_ids = request.POST.getlist('document_ids')
        current_folder = request.POST.get('current_folder')
        
        # Debug information
        logger.info(f"Adding documents to transaction {pk}. Selected document IDs: {document_ids}")
        logger.info(f"Current folder: {current_folder}")
        
        if not document_ids:
            if isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, 'No items selected.')
                return redirect('transaction-detail', pk=transaction.pk)
            return Response({'error': 'No items selected'}, status=status.HTTP_400_BAD_REQUEST)
        
        # Get documents and folders from general dataroom
        items = Document.objects.filter(
            id__in=document_ids,
            dataroom__business_profile=transaction.startup
        )
        
        logger.info(f"Found {items.count()} items matching the selected IDs")
        
        # Process items
        added_count = 0
        processed_paths = set()  # Keep track of processed document paths
        processed_ids = set()    # Keep track of processed document IDs

        def add_parent_folders(document):
            """Recursively add all parent folders of a document"""
            nonlocal added_count
            
            # If document has no parent or parent already processed, return
            if not document.parent or document.parent.id in processed_ids:
                return
                
            logger.info(f"Adding parent folder: {document.parent.document_name} (ID: {document.parent.id})")
            
            # First add grandparent folders recursively
            add_parent_folders(document.parent)
            
            # Now add this parent folder if not already added
            if not TransactionDocument.objects.filter(
                transaction=transaction,
                document=document.parent
            ).exists() and document.parent.id not in processed_ids:
                TransactionDocument.objects.create(
                    transaction=transaction,
                    document=document.parent,
                    uploaded_by=request.user,
                    version=1,
                    is_latest=True
                )
                added_count += 1
                processed_ids.add(document.parent.id)
                logger.info(f"Added parent folder: {document.parent.document_name}")

        def add_folder_recursively(folder):
            """Helper function to recursively add a folder and all its contents"""
            nonlocal added_count
            
            logger.info(f"Processing folder: {folder.document_name} (ID: {folder.id})")
            
            # Add the folder itself if not already added
            if not TransactionDocument.objects.filter(
                transaction=transaction,
                document=folder
            ).exists() and folder.id not in processed_ids:
                TransactionDocument.objects.create(
                    transaction=transaction,
                    document=folder,
                    uploaded_by=request.user,
                    version=1,
                    is_latest=True
                )
                added_count += 1
                processed_ids.add(folder.id)
                logger.info(f"Added folder: {folder.document_name}")
            
            # Get all child items (both folders and files)
            children = Document.objects.filter(
                dataroom=transaction.startup.dataroom,
                parent=folder
            )
            
            logger.info(f"Found {children.count()} children in folder {folder.document_name}")
            
            # Process each child
            for child in children:
                if child.is_folder:
                    # Recursively process subfolders
                    add_folder_recursively(child)
                else:
                    # Add document if not already added
                    if not TransactionDocument.objects.filter(
                        transaction=transaction,
                        document=child
                    ).exists() and child.document_path not in processed_paths and child.id not in processed_ids:
                        TransactionDocument.objects.create(
                            transaction=transaction,
                            document=child,
                            uploaded_by=request.user,
                            version=1,
                            is_latest=True
                        )
                        added_count += 1
                        processed_paths.add(child.document_path)
                        processed_ids.add(child.id)
                        logger.info(f"Added document: {child.document_name}")
        
        # First we need to ensure all parent folders are added for each selected document
        for item in items:
            if not item.is_folder:
                # For regular documents, add all parent folders first
                logger.info(f"Checking parent folders for document: {item.document_name}")
                add_parent_folders(item)
        
        # Now process each selected item
        for item in items:
            if item.is_folder:
                logger.info(f"Processing selected folder: {item.document_name}")
                add_folder_recursively(item)
            else:
                # Regular document
                logger.info(f"Processing selected document: {item.document_name}")
                if not TransactionDocument.objects.filter(
                    transaction=transaction,
                    document=item
                ).exists() and item.document_path not in processed_paths and item.id not in processed_ids:
                    TransactionDocument.objects.create(
                        transaction=transaction,
                        document=item,
                        uploaded_by=request.user,
                        version=1,
                        is_latest=True
                    )
                    added_count += 1
                    processed_paths.add(item.document_path)
                    processed_ids.add(item.id)
                    logger.info(f"Added document: {item.document_name}")
        
        logger.info(f"Total items added: {added_count}")
        
        if isinstance(request.accepted_renderer, TemplateHTMLRenderer):
            if added_count > 0:
                messages.success(request, f'{added_count} item(s) added to transaction successfully.')
            else:
                messages.info(request, 'Selected items were already in the transaction.')
            return redirect('transaction-detail', pk=transaction.pk)
        
        return Response({
            'message': f'{added_count} item(s) added to transaction',
            'added_count': added_count
        })

    @action(detail=True, methods=['post'])
    def upload_documents(self, request, pk=None):
        """Upload new files to dataroom and add them to transaction"""
        transaction = self.get_object()
        
        # Debug logging
        logger.info(f"upload_documents called for transaction {pk}")
        logger.info(f"Request method: {request.method}")
        logger.info(f"Content type: {request.content_type}")
        logger.info(f"POST data: {request.POST}")
        logger.info(f"FILES data: {request.FILES}")
        
        # Check if user can manage transaction documents (owners, admins, editors)
        if not (transaction.owner == request.user or can_manage_transaction_documents(request.user, transaction.startup)):
            if isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, 'You do not have permission to upload documents to this transaction.')
                return redirect('transaction-detail', pk=transaction.pk)
            return Response({'error': 'Permission denied'}, status=status.HTTP_403_FORBIDDEN)
        
        # Get target folder
        target_folder_id = request.POST.get('target_folder', '')
        target_folder = None
        
        logger.info(f"Target folder ID: {target_folder_id}")
        
        if target_folder_id:
            try:
                target_folder = Document.objects.get(
                    id=target_folder_id,
                    is_folder=True,
                    dataroom__business_profile=transaction.startup
                )
                logger.info(f"Found target folder: {target_folder.document_name}")
            except Document.DoesNotExist:
                logger.error(f"Target folder {target_folder_id} not found")
                if isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                    messages.error(request, 'Selected folder not found.')
                    return redirect('transaction-detail', pk=transaction.pk)
                return Response({'error': 'Selected folder not found'}, status=status.HTTP_400_BAD_REQUEST)
        
        # Handle uploaded files
        files = request.FILES.getlist('files')
        
        logger.info(f"Number of files: {len(files)}")
        for file in files:
            logger.info(f"File: {file.name}, Size: {file.size}")
        
        if not files:
            logger.warning("No files found in the request")
            if isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, 'No files were uploaded.')
                return redirect('transaction-detail', pk=transaction.pk)
            return Response({'error': 'No files were uploaded'}, status=status.HTTP_400_BAD_REQUEST)
        
        # Process the files
        dataroom = transaction.startup.dataroom
        added_count = 0
        
        for file in files:
            try:
                # Get file extension and determine document type
                file_ext = file.name.split('.')[-1].lower() if '.' in file.name else ''
                
                # Map common file extensions to simplified types
                doc_type = {
                    'xlsx': 'application/xlsx',
                    'xls': 'application/xlsx',
                    'docx': 'application/docx',
                    'doc': 'application/docx',
                    'txt': 'text/plain',
                    'csv': 'text/csv',
                    'pdf': 'application/pdf',
                    'png': 'image/png',
                    'jpg': 'image/jpeg',
                    'jpeg': 'image/jpeg'
                }.get(file_ext, file.content_type if hasattr(file, 'content_type') else 'application/octet-stream')
                
                # Create the document record
                document = Document.objects.create(
                    dataroom=dataroom,
                    document_name=file.name,
                    document_type=doc_type,
                    size=file.size,
                    owner=request.user,
                    parent=target_folder
                )
                
                # Set the document path (will be done automatically in save method)
                document.save()
                
                # Upload the file to storage (implement as needed)
                # For simplicity, we'll assume direct file storage
                # In production, you'd want to use something like S3 storage
                try:
                    # Create the initial document version
                    # Upload the file to S3 with proper folder structure
                    business_profile = transaction.startup
                    
                    # Get document path based on parent hierarchy
                    document_path = document.document_path
                    
                    # Upload file to S3
                    success, s3_url = upload_dataroom_file_to_s3(
                        file,
                        business_profile.user_profile_type,
                        str(business_profile.id),
                        str(dataroom.id),
                        document_path
                    )
                    
                    if not success:
                        raise Exception(f"Failed to upload file to S3: {s3_url}")
                    
                    # Create the version with the S3 URL
                    version = DocumentVersion.objects.create(
                        document=document,
                        uploaded_by=request.user,
                        document_path=s3_url,  # Use the S3 URL returned from upload function
                        version_number=1,
                        archived=False
                    )
                    
                    # Update document with latest version
                    document.latest_version = version
                    document.save()
                    
                    # Link to transaction
                    TransactionDocument.objects.create(
                        transaction=transaction,
                        document=document,
                        uploaded_by=request.user,
                        version=1,
                        is_latest=True
                    )
                    
                    added_count += 1
                    logger.info(f"Successfully uploaded and added document: {file.name}")
                except Exception as e:
                    logger.error(f"Error processing document version for {file.name}: {str(e)}", exc_info=True)
                    # If an error occurs with the version, delete the document to avoid orphaned records
                    try:
                        document.delete()
                    except Exception:
                        pass
            except Exception as e:
                logger.error(f"Error processing file {file.name}: {str(e)}")
        
        logger.info(f"Total files added: {added_count}")
        
        if isinstance(request.accepted_renderer, TemplateHTMLRenderer):
            if added_count > 0:
                messages.success(request, f'{added_count} file(s) uploaded and added to transaction successfully.')
            else:
                messages.error(request, 'Failed to upload files. Please try again.')
            
            return redirect('transaction-detail', pk=transaction.pk)
        
        return Response({
            'message': f'{added_count} file(s) uploaded and added to transaction',
            'added_count': added_count
        })

    @action(detail=True, methods=['post'], url_path='remove-document/(?P<doc_id>[^/.]+)')
    def remove_document(self, request, pk=None, doc_id=None):
        """Remove a document from the transaction (soft delete)"""
        transaction = self.get_object()
        current_folder = request.GET.get('folder', '')
        
        # Check if user can manage transaction documents (owners, admins, editors)
        if not (transaction.owner == request.user or can_manage_transaction_documents(request.user, transaction.startup)):
            if isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, 'You do not have permission to remove documents from this transaction.')
                return redirect('transaction-detail', pk=transaction.pk)
            return Response({'error': 'Permission denied'}, status=status.HTTP_403_FORBIDDEN)
        
        try:
            transaction_document = TransactionDocument.objects.get(
                id=doc_id,
                transaction=transaction
            )
            transaction_document.delete()
            
            if isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.success(request, 'Document removed from transaction successfully.')
                redirect_url = reverse('transaction-detail', kwargs={'pk': transaction.pk})
                if current_folder:
                    redirect_url = f"{redirect_url}?folder={current_folder}"
                return redirect(redirect_url)
            
            return Response({'message': 'Document removed from transaction'}, status=status.HTTP_200_OK)
            
        except TransactionDocument.DoesNotExist:
            if isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, 'Document not found in transaction.')
                redirect_url = reverse('transaction-detail', kwargs={'pk': transaction.pk})
                if current_folder:
                    redirect_url = f"{redirect_url}?folder={current_folder}"
                return redirect(redirect_url)
            
            return Response(
                {'error': 'Document not found in transaction'}, 
                status=status.HTTP_404_NOT_FOUND
            )

    @action(detail=True, methods=['get'])
    def preview_document(self, request, pk=None, document_id=None):
        """Preview a document from a transaction context"""
        logger.info(f"TransactionViewSet.preview_document called with pk={pk}, document_id={document_id}")
        
        try:
            # Log request information
            logger.info(f"Request user: {request.user.email}, User ID: {request.user.id}")
            logger.info(f"Document ID (raw): {document_id}, Type: {type(document_id)}")
            
            # Ensure document_id is a valid UUID
            try:
                # If it's a string, try to convert it to UUID
                if isinstance(document_id, str):
                    import uuid
                    document_id = uuid.UUID(document_id)
                    logger.info(f"Converted string document_id to UUID: {document_id}")
                # If it's already a UUID object, use it as is
            except (ValueError, TypeError, AttributeError) as e:
                logger.error(f"Invalid document_id format: {document_id}, Error: {str(e)}")
                messages.error(request, 'Invalid document ID format.')
                return redirect('transaction-detail', pk=pk)
            
            transaction = self.get_object()
            logger.info(f"Transaction found: {transaction.id}, Owner: {transaction.owner.email}")
            
            # Check if user has access to the transaction
            has_access = False
            
            # User is transaction owner
            if transaction.owner == request.user:
                has_access = True
                logger.info(f"User has access as transaction owner")
            
            # User has transaction access through business profile
            if not has_access:
                user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
                logger.info(f"Checking business profile access: {user_business_profile}")
                
                if user_business_profile and user_business_profile.business_profile:
                    access_exists = TransactionAccess.objects.filter(
                        transaction=transaction,
                        investor=user_business_profile.business_profile,
                        can_view=True,
                        invitation_accepted=True
                    ).exists()
                    
                    if access_exists:
                        has_access = True
                        logger.info(f"User has access through business profile")
                    else:
                        logger.info(f"No business profile access found")
                else:
                    logger.info(f"User has no business profile")
            
            if not has_access:
                logger.warning(f"Access denied for user {request.user.id} to transaction {transaction.id}")
                messages.error(request, 'You do not have permission to view documents in this transaction.')
                return redirect('transaction-detail', pk=transaction.pk)
            
            # Check if document exists in transaction
            try:
                logger.info(f"Looking for document {document_id} in transaction {transaction.id}")
                transaction_document = TransactionDocument.objects.get(
                    transaction=transaction,
                    document_id=document_id
                )
                logger.info(f"Transaction document found: {transaction_document.id}, Document: {transaction_document.document.id}")
                logger.info(f"Document name: {transaction_document.document.document_name}, Type: {transaction_document.document.document_type}")
                logger.info(f"Document version in transaction: {transaction_document.version}")
                
                # Log document attributes for debugging
                from core.models import Document
                try:
                    doc = Document.objects.get(id=document_id)
                    logger.info(f"Document exists with name: {doc.document_name}")
                    logger.info(f"Document direct query attributes: {doc.__dict__}")
                except Document.DoesNotExist:
                    logger.error(f"Document with ID {document_id} does not exist in Document model")
                except Exception as e:
                    logger.error(f"Error looking up document directly: {str(e)}")
                    
            except TransactionDocument.DoesNotExist:
                logger.error(f"Document {document_id} not found in transaction {transaction.id}")
                messages.error(request, 'Document not found in this transaction.')
                return redirect('transaction-detail', pk=transaction.pk)
            except Exception as e:
                logger.error(f"Error finding transaction document: {str(e)}")
                messages.error(request, f'Error finding document in transaction: {str(e)}')
                return redirect('transaction-detail', pk=transaction.pk)
            
            # Redirect to the document preview view with specific version in URL
            logger.info(f"Redirecting to document preview with specific version {transaction_document.version}")
            try:
                # First, set the transaction_document attribute on the request (as backup)
                request.transaction_document = transaction_document
                
                # Create a URL with the specific version parameter
                from django.urls import reverse
                preview_url = reverse('document_preview', kwargs={'document_id': document_id})
                preview_url = f"{preview_url}?version={transaction_document.version}&from_transaction={transaction.id}"
                
                logger.info(f"Redirecting to URL: {preview_url}")
                return redirect(preview_url)
            except Exception as e:
                logger.exception(f"Error creating preview URL: {str(e)}")
                messages.error(request, f'Error previewing document: {str(e)}')
                return redirect('transaction-detail', pk=transaction.pk)
                
        except Exception as e:
            logger.exception(f"Unhandled exception in preview_document: {str(e)}")
            messages.error(request, f'An error occurred: {str(e)}')
            return redirect('transaction-detail', pk=transaction.pk)

    @action(detail=True, methods=['get'])
    def search_investors(self, request, pk=None):
        """
        Search for investors to invite to the transaction.
        """
        query = request.GET.get('q', '')
        if not query:
            return Response([])

        transaction = self.get_object()
        
        # Search for business profiles of type investor where owner's name or company name matches query
        name_parts = query.split()
        name_query = Q()
        
        # Handle full name search
        if len(name_parts) > 1:
            # Search for "first_name last_name" and "last_name first_name" combinations
            for i in range(len(name_parts) - 1):
                possible_first = ' '.join(name_parts[:i + 1])
                possible_last = ' '.join(name_parts[i + 1:])
                name_query |= (
                    Q(owner__first_name__icontains=possible_first) & 
                    Q(owner__last_name__icontains=possible_last)
                ) | (
                    Q(owner__first_name__icontains=possible_last) & 
                    Q(owner__last_name__icontains=possible_first)
                )
        
        # Add single name search
        for name_part in name_parts:
            name_query |= (
                Q(owner__first_name__icontains=name_part) |
                Q(owner__last_name__icontains=name_part)
            )
        
        # Add company name search
        name_query |= Q(company_name__icontains=query)
        
        investors = BusinessProfile.objects.select_related('owner').filter(
            name_query,
            user_profile_type=BusinessProfile.UserProfileType.INVESTOR
        ).exclude(
            # Exclude investors who already have access to this transaction
            transaction_access__transaction=transaction
        ).distinct()[:5]  # Limit to 5 results

        results = [{
            'id': str(investor.id),
            'company_name': investor.company_name,
            'owner_name': investor.owner.get_full_name(),
            'email': investor.owner.email
        } for investor in investors]

        return Response(results)

    @action(detail=True, methods=['post'])
    def invite_investor(self, request, pk=None):
        """
        Invite an investor to the transaction with specified access permissions.
        """
        transaction = self.get_object()
        investor_id = request.data.get('investor_id')
        can_view = request.data.get('can_view', True)
        can_download = request.data.get('can_download', False)
        can_edit = request.data.get('can_edit', False)

        if not investor_id:
            return Response({
                'error': 'Investor ID is required'
            }, status=status.HTTP_400_BAD_REQUEST)

        try:
            investor = BusinessProfile.objects.get(
                id=investor_id,
                user_profile_type=BusinessProfile.UserProfileType.INVESTOR
            )
        except BusinessProfile.DoesNotExist:
            return Response({
                'error': 'Invalid investor ID'
            }, status=status.HTTP_400_BAD_REQUEST)

        # Check if invitation already exists
        existing_access = TransactionAccess.objects.filter(
            transaction=transaction,
            investor=investor
        ).first()

        if existing_access:
            # Update existing access permissions
            existing_access.can_view = can_view
            existing_access.can_download = can_download
            existing_access.can_edit = can_edit
            existing_access.save()
            return Response({
                'message': 'Access permissions updated successfully'
            })

        # Generate invitation token
        invitation_token = str(uuid.uuid4())

        # Create new access permission
        access = TransactionAccess.objects.create(
            transaction=transaction,
            investor=investor,
            granted_by=request.user,
            can_view=can_view,
            can_download=can_download,
            can_edit=can_edit,
            invitation_token=invitation_token,
            email=investor.owner.email,
            invitation_accepted=False
        )

        # Send notification email
        context = {
            'transaction_name': str(transaction),
            'shared_by': request.user.get_full_name() or request.user.email,
            'company_name': transaction.startup.company_name,
            'can_view': can_view,
            'can_download': can_download,
            'can_edit': can_edit,
            'invitation_token': invitation_token,
            'year': datetime.now().year,
            **get_theme_context()  # Include theme colors
        }
        
        # Render HTML email
        html_message = render_to_string('emails/transaction_access_notification.html', context)
        
        # Create plain text version
        plain_message = f"""
Access granted to transaction: {transaction}

{context['shared_by']} has granted you access to a transaction for {context['company_name']}.

Access Permissions:
{' - View transaction details' if can_view else ''}
{' - Download transaction documents' if can_download else ''}
{' - Upload new document versions' if can_edit else ''}

You can access this transaction from your dashboard.

Best regards,
The Waafir Team
        """
        
        try:
            send_mail(
                subject=f'Access granted to transaction: {transaction}',
                message=plain_message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[investor.owner.email],
                html_message=html_message,
                fail_silently=False
            )
        except Exception as e:
            logger.error(f"Failed to send invitation email: {str(e)}")
            # Delete the access if email fails
            access.delete()
            return Response({
                'error': 'Failed to send invitation email'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        return Response({
            'message': 'Access granted successfully'
        }, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def invite_investors(self, request, pk=None):
        """
        Invite multiple investors to the transaction with specified access permissions.
        """
        transaction = self.get_object()
        investor_ids = request.data.get('investor_ids', [])
        can_view = request.data.get('can_view', True)
        can_download = request.data.get('can_download', False)
        can_edit = request.data.get('can_edit', False)

        if not investor_ids or not isinstance(investor_ids, list) or len(investor_ids) == 0:
            return Response({
                'error': 'At least one investor ID is required'
            }, status=status.HTTP_400_BAD_REQUEST)

        successful_invitations = []
        failed_invitations = []

        for investor_id in investor_ids:
            try:
                investor = BusinessProfile.objects.get(
                    id=investor_id,
                    user_profile_type=BusinessProfile.UserProfileType.INVESTOR
                )
            except BusinessProfile.DoesNotExist:
                failed_invitations.append({
                    'investor_id': investor_id,
                    'reason': 'Invalid investor ID'
                })
                continue

            # Check if invitation already exists
            existing_access = TransactionAccess.objects.filter(
                transaction=transaction,
                investor=investor
            ).first()

            if existing_access:
                # Update existing access permissions
                existing_access.can_view = can_view
                existing_access.can_download = can_download
                existing_access.can_edit = can_edit
                existing_access.save()
                
                successful_invitations.append({
                    'investor_id': investor_id,
                    'access_id': str(existing_access.id),
                    'email': investor.owner.email,
                    'company_name': investor.company_name,
                    'can_view': can_view,
                    'can_download': can_download,
                    'can_edit': can_edit,
                    'updated': True
                })
                continue

            # Generate invitation token
            invitation_token = str(uuid.uuid4())

            # Create new access permission
            access = TransactionAccess.objects.create(
                transaction=transaction,
                investor=investor,
                granted_by=request.user,
                can_view=can_view,
                can_download=can_download,
                can_edit=can_edit,
                invitation_token=invitation_token,
                email=investor.owner.email,
                invitation_accepted=False
            )

            # Send notification email
            context = {
                'transaction_name': str(transaction),
                'shared_by': request.user.get_full_name() or request.user.email,
                'company_name': transaction.startup.company_name,
                'can_view': can_view,
                'can_download': can_download,
                'can_edit': can_edit,
                'invitation_token': invitation_token,
                'year': datetime.now().year,
                **get_theme_context()  # Include theme colors
            }
            
            # Render HTML email
            html_message = render_to_string('emails/transaction_access_notification.html', context)
            
            # Create plain text version
            plain_message = f"""
Access granted to transaction: {transaction}

{context['shared_by']} has granted you access to a transaction for {context['company_name']}.

Access Permissions:
{' - View transaction details' if can_view else ''}
{' - Download transaction documents' if can_download else ''}
{' - Upload new document versions' if can_edit else ''}

You can access this transaction from your dashboard.

Best regards,
The Waafir Team
            """
            
            try:
                send_mail(
                    subject=f'Access granted to transaction: {transaction}',
                    message=plain_message,
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[investor.owner.email],
                    html_message=html_message,
                    fail_silently=False
                )
                
                successful_invitations.append({
                    'investor_id': investor_id,
                    'access_id': str(access.id),
                    'email': investor.owner.email,
                    'company_name': investor.company_name,
                    'can_view': can_view,
                    'can_download': can_download,
                    'can_edit': can_edit,
                    'updated': False
                })
            except Exception as e:
                logger.error(f"Failed to send invitation email: {str(e)}")
                # Delete the access if email fails
                access.delete()
                failed_invitations.append({
                    'investor_id': investor_id,
                    'reason': 'Failed to send invitation email'
                })

        # Prepare response message
        if len(successful_invitations) > 0:
            if len(successful_invitations) == 1:
                message = 'Access granted successfully to 1 investor'
            else:
                message = f'Access granted successfully to {len(successful_invitations)} investors'
                
            if len(failed_invitations) > 0:
                message += f' ({len(failed_invitations)} failed)'
                
            return Response({
                'message': message,
                'invitations': successful_invitations,
                'failed': failed_invitations if len(failed_invitations) > 0 else None
            }, status=status.HTTP_201_CREATED)
        else:
            return Response({
                'error': 'Failed to grant access to any investors',
                'failed': failed_invitations
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=['post'])
    def accept_invitation(self, request, pk=None):
        """
        Accept an invitation to access a transaction.
        """
        transaction = self.get_object()
        invitation_token = request.data.get('invitation_token')

        if not invitation_token:
            return Response({
                'error': 'Invitation token is required'
            }, status=status.HTTP_400_BAD_REQUEST)

        access = get_object_or_404(
            TransactionAccess,
            transaction=transaction,
            invitation_token=invitation_token,
            email=request.user.email,
            invitation_accepted=False
        )

        # Get or create investor's business profile
        business_profile = BusinessProfile.objects.filter(
            owner=request.user
        ).first()

        if not business_profile:
            return Response({
                'error': 'You need to create a business profile first'
            }, status=status.HTTP_400_BAD_REQUEST)

        # Update access permission
        access.investor = business_profile
        access.invitation_accepted = True
        access.save()

        return Response({
            'message': 'Invitation accepted successfully'
        })

    @action(detail=True, methods=['post'], url_path='resend-invitation/(?P<access_id>[^/.]+)')
    def resend_invitation(self, request, pk=None, access_id=None):
        """Resend invitation email to a pending user"""
        try:
            transaction = self.get_object()
            access = transaction.access_permissions.get(id=access_id)
            
            # Add email resending logic here
            # For example:
            # access.resend_invitation_email()
            
            if isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.success(request, 'Invitation has been resent successfully.')
                return redirect('transaction-detail', pk=transaction.pk)
            
            return Response({'message': 'Invitation resent successfully'})
            
        except (Transaction.DoesNotExist, TransactionAccess.DoesNotExist):
            if isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, 'Unable to resend invitation. Please try again.')
                return redirect('transaction-detail', pk=transaction.pk)
            
            return Response(
                {'error': 'Transaction or access permission not found'}, 
                status=status.HTTP_404_NOT_FOUND
            )

class TransactionForm(forms.ModelForm):
    class Meta:
        model = Transaction
        fields = [
            'startup',
            'transaction_type',
            'custom_transaction_type',
            'currency',
            'target_size',
            'target_closing_date'
        ]
        widgets = {
            'startup': forms.Select(attrs={'class': 'form-select'}),
            'transaction_type': forms.Select(attrs={'class': 'form-select'}),
            'custom_transaction_type': forms.TextInput(attrs={'class': 'form-control'}),
            'currency': forms.Select(attrs={'class': 'form-select'}),
            'target_size': forms.NumberInput(attrs={'class': 'form-control'}),
            'target_closing_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        if user:
            self.fields['startup'].queryset = BusinessProfile.objects.filter(owner=user)
        
        # Make fields required
        self.fields['transaction_type'].required = True
        self.fields['currency'].required = True
        self.fields['target_size'].required = True
        self.fields['target_closing_date'].required = True

    def clean(self):
        cleaned_data = super().clean()
        transaction_type = cleaned_data.get('transaction_type')
        custom_transaction_type = cleaned_data.get('custom_transaction_type')
        target_size = cleaned_data.get('target_size')
        target_closing_date = cleaned_data.get('target_closing_date')
        
        # Validate custom transaction type
        if transaction_type == 'OTHER' and not custom_transaction_type:
            self.add_error('custom_transaction_type', 'Custom transaction type is required when selecting "Other"')
        
        # Validate target size
        if target_size is not None and target_size <= 0:
            self.add_error('target_size', 'Target size must be greater than zero')
        
        # Validate target closing date
        from datetime import date
        if target_closing_date and target_closing_date < date.today():
            self.add_error('target_closing_date', 'Target closing date cannot be in the past')
        
        return cleaned_data

    def clean_custom_transaction_type(self):
        transaction_type = self.cleaned_data.get('transaction_type')
        custom_transaction_type = self.cleaned_data.get('custom_transaction_type')
        
        if transaction_type != 'OTHER':
            return None
        return custom_transaction_type

class TransactionDetailView(LoginRequiredMixin, DetailView):
    model = Transaction
    template_name = 'transactions/detail.html'
    context_object_name = 'transaction'

    def get_queryset(self):
        """
        Filter transactions based on user's startup ownership or permissions
        """
        return Transaction.objects.filter(
            Q(startup__owner=self.request.user) |
            Q(access_permissions__investor__owner=self.request.user)
        ).distinct()
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        transaction = self.object
        
        # Calculate progress percentage
        if transaction.target_size and transaction.target_size > 0:
            progress = (transaction.total_commitment_size / transaction.target_size) * 100
            context['progress_percentage'] = min(100, round(progress))
        else:
            context['progress_percentage'] = 0
        
        try:
            # Get current folder from query params, default to root (None)
            current_folder_id = self.request.GET.get('folder')
            current_folder = None
            
            if current_folder_id:
                try:
                    current_folder = Document.objects.get(
                        id=current_folder_id,
                        is_folder=True
                    )
                except Document.DoesNotExist:
                    logger.warning(f"Folder {current_folder_id} not found, defaulting to root")
            
            # Build breadcrumb trail
            breadcrumbs = []
            if current_folder:
                folder = current_folder
                while folder:
                    breadcrumbs.insert(0, folder)
                    folder = folder.parent
            
            # Get all transaction documents with necessary relations
            transaction_docs = transaction.documents.select_related(
                'document',
                'document__parent',
                'uploaded_by'
            ).all()
            
            # Get existing document IDs in the transaction
            existing_document_ids = set(doc.document.id for doc in transaction_docs)
            
            # Filter documents based on current folder
            current_folder_docs = [
                doc for doc in transaction_docs 
                if doc.document.parent == current_folder
            ]
            
            # Sort documents - folders first, then files alphabetically
            current_folder_docs.sort(
                key=lambda x: (
                    not x.document.is_folder,  # Folders first
                    x.document.document_name.lower()  # Then alphabetically
                )
            )
            
            context.update({
                'current_folder': current_folder,
                'breadcrumbs': breadcrumbs,
                'current_folder_docs': current_folder_docs,
            })
            
            # For the Add Documents modal
            if hasattr(transaction.startup, 'dataroom') and transaction.startup.dataroom:
                # Get all documents and folders in current directory
                base_query = Document.objects.filter(
                    dataroom=transaction.startup.dataroom,
                    parent=current_folder
                )
                
                # Get folders first
                folders = base_query.filter(is_folder=True).order_by('document_name')
                
                # Get available documents (not already in transaction)
                available_documents = base_query.filter(
                    is_folder=False,
                    archived=False
                ).exclude(
                    id__in=existing_document_ids
                ).order_by('document_name')
                
                # Get all documents in the folder (including those already in transaction)
                all_folder_documents = base_query.filter(
                    is_folder=False
                ).order_by('document_name')
                
                context.update({
                    'folders': folders,
                    'available_documents': available_documents,
                    'all_folder_documents': all_folder_documents,
                    'existing_document_ids': existing_document_ids,
                })
                
                # Get all folders for the upload form dropdown
                all_folders = Document.objects.filter(
                    dataroom=transaction.startup.dataroom,
                    is_folder=True
                ).order_by('document_name')
                
                context['all_folders'] = all_folders
            
        except Exception as e:
            logger.error(f"Error processing documents for transaction {transaction.id}: {str(e)}", exc_info=True)
            context.update({
                'current_folder': None,
                'breadcrumbs': [],
                'current_folder_docs': [],
                'folders': [],
                'available_documents': [],
                'all_folder_documents': [],
                'existing_document_ids': []
            })
        
        return context

    def get_template_names(self):
        """Return different template for modal view"""
        if self.request.GET.get('modal') == 'add_documents':
            # If it's an AJAX request, return only the modal content template
            if self.request.GET.get('ajax') == 'true' or self.request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return ['transactions/includes/modal_folder_content.html']
            return ['transactions/includes/transaction_content.html']
        return [self.template_name] 