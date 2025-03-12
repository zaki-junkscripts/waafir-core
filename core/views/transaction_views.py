from rest_framework import viewsets, permissions, status
from rest_framework.response import Response
from rest_framework.decorators import action
from django.shortcuts import get_object_or_404, render, redirect
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import ListView, CreateView, UpdateView, TemplateView, DetailView
from django.urls import reverse_lazy
from django.db.models import Count, Sum, Q
from django.utils import timezone
from datetime import timedelta
from decimal import Decimal
from core.models import Transaction, BusinessProfile, Document, TransactionDocument
from core.serializers.transaction_serializer import TransactionSerializer
from core.permissions import IsStartupOwner
from django.contrib import messages
from django import forms
from rest_framework.renderers import JSONRenderer, TemplateHTMLRenderer
import logging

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
                
                # Check if user has direct ownership or edit permission
                has_permission = (
                    transaction.owner == request.user or
                    transaction.access_permissions.filter(
                        investor__owner=request.user,
                        can_edit=True
                    ).exists()
                )
                
                if not has_permission:
                    messages.error(request, 'You do not have permission to edit this transaction.')
                    return redirect('transaction-list')
                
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
        document_ids = request.POST.getlist('document_ids')
        current_folder = request.POST.get('current_folder')
        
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
        
        # Process items
        added_count = 0
        processed_paths = set()  # Keep track of processed document paths

        def add_folder_recursively(folder):
            """Helper function to recursively add a folder and all its contents"""
            nonlocal added_count
            
            # Add the folder itself if not already added
            if not TransactionDocument.objects.filter(
                transaction=transaction,
                document=folder
            ).exists():
                TransactionDocument.objects.create(
                    transaction=transaction,
                    document=folder,
                    uploaded_by=request.user,
                    version=1,
                    is_latest=True
                )
                added_count += 1
            
            # Get all child items (both folders and files)
            children = Document.objects.filter(
                dataroom=transaction.startup.dataroom,
                parent=folder
            )
            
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
                    ).exists() and child.document_path not in processed_paths:
                        TransactionDocument.objects.create(
                            transaction=transaction,
                            document=child,
                            uploaded_by=request.user,
                            version=1,
                            is_latest=True
                        )
                        added_count += 1
                        processed_paths.add(child.document_path)
        
        # Process each selected item
        for item in items:
            if item.is_folder:
                add_folder_recursively(item)
            else:
                # Regular document
                if not TransactionDocument.objects.filter(
                    transaction=transaction,
                    document=item
                ).exists() and item.document_path not in processed_paths:
                    TransactionDocument.objects.create(
                        transaction=transaction,
                        document=item,
                        uploaded_by=request.user,
                        version=1,
                        is_latest=True
                    )
                    added_count += 1
                    processed_paths.add(item.document_path)
        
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

    @action(detail=True, methods=['post'], url_path='remove-document/(?P<doc_id>[^/.]+)')
    def remove_document(self, request, pk=None, doc_id=None):
        """Remove a document from the transaction (soft delete)"""
        transaction = self.get_object()
        
        try:
            transaction_document = TransactionDocument.objects.get(
                id=doc_id,
                transaction=transaction
            )
            transaction_document.delete()
            
            if isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.success(request, 'Document removed from transaction successfully.')
                return redirect('transaction-detail', pk=transaction.pk)
            
            return Response({'message': 'Document removed from transaction'}, status=status.HTTP_200_OK)
            
        except TransactionDocument.DoesNotExist:
            if isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, 'Document not found in transaction.')
                return redirect('transaction-detail', pk=transaction.pk)
            
            return Response(
                {'error': 'Document not found in transaction'}, 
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
        return Transaction.objects.filter(startup__owner=self.request.user)
    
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
            
            # Debug logging
            logger.debug(f"Current folder: {current_folder.document_name if current_folder else 'Root'}")
            logger.debug(f"Found {len(current_folder_docs)} documents in current folder")
            logger.debug(f"Folders: {[doc.document.document_name for doc in current_folder_docs if doc.document.is_folder]}")
            logger.debug(f"Files: {[doc.document.document_name for doc in current_folder_docs if not doc.document.is_folder]}")
            
            # Add to context
            context.update({
                'current_folder': current_folder,
                'breadcrumbs': breadcrumbs,
                'current_folder_docs': current_folder_docs,
            })
            
            # For the Add Documents modal
            if hasattr(transaction.startup, 'dataroom') and transaction.startup.dataroom:
                # Get available documents and folders in current directory
                base_query = Document.objects.filter(
                    dataroom=transaction.startup.dataroom,
                    parent=current_folder
                )
                
                # Get folders first
                folders = base_query.filter(
                    is_folder=True
                ).order_by('document_name')
                
                # Then get documents (excluding ones already in transaction)
                existing_document_ids = set(doc.document.id for doc in transaction_docs)
                documents = base_query.filter(
                    is_folder=False
                ).exclude(
                    id__in=existing_document_ids
                ).order_by('document_name')
                
                context.update({
                    'folders': folders,
                    'available_documents': documents,
                })
            
        except Exception as e:
            logger.error(f"Error processing documents for transaction {transaction.id}: {str(e)}", exc_info=True)
            context.update({
                'current_folder': None,
                'breadcrumbs': [],
                'current_folder_docs': [],
                'folders': [],
                'available_documents': []
            })
        
        return context 