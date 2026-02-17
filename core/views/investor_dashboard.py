from plumbing import MetricProcessor
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import ListView, DetailView, TemplateView
from django.contrib import messages
from django.db.models import Sum, Count, Q, Avg
from django.utils import timezone
from datetime import timedelta
from decimal import Decimal
import random
import json
import logging
from django.contrib.auth.decorators import login_required
from django.urls import reverse
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger

from core.models import (
    Transaction, BusinessProfile, TransactionAccess, 
    UserBusinessProfile, TransactionDocument, Document
)
from django.contrib import messages
from django.shortcuts import redirect, render, get_object_or_404
from core.models import Transaction, TransactionAccess, UserBusinessProfile
from django.middleware.csrf import get_token
from core.utils.profile_utils import get_active_business_profile

logger = logging.getLogger(__name__)

class InvestorStartupDashboardView(LoginRequiredMixin, ListView):
    """View for investors to see all startups that have invited them"""
    template_name = 'investor/startup_list.html'
    login_url = 'login'
    context_object_name = 'startups'
    
    def dispatch(self, request, *args, **kwargs):
        # Check if user's active profile is an investor
        active_profile_id = request.session.get('active_business_profile_id')
        
        if active_profile_id:
            try:
                # Get the active business profile
                active_business_profile = UserBusinessProfile.objects.select_related(
                    'business_profile'
                ).get(
                    id=active_profile_id,
                    user=request.user
                )
                
                # If user's active profile is not an investor, redirect to transaction dashboard
                if not active_business_profile.business_profile.is_investor():
                    messages.info(request, "This dashboard is only accessible to investor profiles.")
                    return redirect('dashboard')
            except (UserBusinessProfile.DoesNotExist, ValueError, TypeError):
                # If there's an error fetching the profile, continue to the view
                pass
                
        return super().dispatch(request, *args, **kwargs)
    
    def get_queryset(self):
        user = self.request.user
        user_business_profile = user.user_business_profiles.select_related('business_profile').first()
        
        if not user_business_profile or not user_business_profile.business_profile.is_investor():
            return BusinessProfile.objects.none()
        
        investor_profile = user_business_profile.business_profile
        
        # Get all startups that have invited this investor via transactions
        # and the invitation has been accepted
        startup_ids = TransactionAccess.objects.filter(
            investor=investor_profile,
            invitation_accepted=True
        ).values_list('transaction__startup_id', flat=True).distinct()
        
        # Filter startups to only include those with analytics dashboard enabled
        return BusinessProfile.objects.filter(
            id__in=startup_ids,
            analytics_dashboard_enabled=True
        )
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = 'Startup Portfolio'
        context['menu_active'] = 'investor_startups'
        return context




class StartupPerformanceDashboardView(LoginRequiredMixin, DetailView):
    """Detailed performance dashboard for a specific startup"""
    template_name = 'investor/startup_performance.html'
    login_url = 'login'
    context_object_name = 'startup'
    model = BusinessProfile
    
    def dispatch(self, request, *args, **kwargs):
        # Check if user's active profile is an investor
        active_profile_id = request.session.get('active_business_profile_id')
        
        if active_profile_id:
            try:
                # Get the active business profile
                active_business_profile = UserBusinessProfile.objects.select_related(
                    'business_profile'
                ).get(
                    id=active_profile_id,
                    user=request.user
                )
                
                # If user's active profile is not an investor, redirect
                if not active_business_profile.business_profile.is_investor():
                    messages.info(request, "This dashboard is only accessible to investor profiles.")
                    return redirect('dashboard')
            except (UserBusinessProfile.DoesNotExist, ValueError, TypeError):
                pass
                
        return super().dispatch(request, *args, **kwargs)
    
    def get_object(self, queryset=None):
        # Get the requested startup
        startup = super().get_object(queryset)
        user = self.request.user
        user_business_profile = user.user_business_profiles.select_related('business_profile').first()
        
        if not user_business_profile or not user_business_profile.business_profile.is_investor():
            messages.error(self.request, "You don't have permission to view this startup's performance.")
            return redirect('investor-startups')
        
        investor_profile = user_business_profile.business_profile
        
        # Check if investor has access to this startup via an accepted transaction invitation
        has_access = TransactionAccess.objects.filter(
            investor=investor_profile,
            transaction__startup=startup,
            invitation_accepted=True
        ).exists()
        
        if not has_access:
            messages.error(self.request, "You don't have permission to view this startup's performance.")
            return redirect('investor-startups')
        
        return startup

        


    def get_context_data(self, **kwargs):
        # 1. Get the base context from the parent (includes the 'startup' object)
        context = super().get_context_data(**kwargs)
        startup = self.object
        
        # 2. Permissions check (The stuff you already have)
        user = self.request.user
        user_profile = user.user_business_profiles.select_related('business_profile').first()
        investor_profile = user_profile.business_profile
        
        # 3. Fire up the new plumbing
        try:
            # We wrap this in a try/except so if S3 is down, the whole page doesn't 500
            processor = MetricProcessor(str(startup.id))
            charts = processor.download_all_today()
            
            # Update context with your charts (this adds 'defaults', 'grade_dist', etc.)
            context.update(charts)
            
            # Add some metadata for the frontend
            context['lender_id'] = processor.lender_id
            context['metric_count'] = len(charts)
            
        except Exception as e:
            # If S3/Athena fails, we send the error message to show in the UI
            context['plumbing_error'] = str(e)
            print(f"DEBUG: Performance Dashboard Error: {e}")

        # 4. ALWAYS return context in a class-based view
        return context 





def handle_investor_ajax_folder_request(request, transaction, transaction_access):
    """
    Handle AJAX requests for folder navigation in investor transaction detail view
    """
    from django.http import HttpResponse
    from django.template.loader import render_to_string
    
    # Get current folder from query params
    current_folder_id = request.GET.get('folder')
    current_folder = None
    breadcrumbs = []
    
    if current_folder_id:
        try:
            current_folder = Document.objects.get(id=current_folder_id, is_folder=True)
            # Build breadcrumb trail
            folder = current_folder
            while folder:
                breadcrumbs.insert(0, folder)
                folder = folder.parent
        except Document.DoesNotExist:
            pass
    
    # Get transaction documents for current folder only
    documents = TransactionDocument.objects.filter(
        transaction=transaction,
        is_latest=True,  # Only get latest versions
        document__parent=current_folder  # Filter by current folder
    ).select_related('document').order_by('document__is_folder', 'document__document_name')
    
    # Calculate folder sizes for transaction documents only
    def calculate_transaction_folder_size(folder_doc, transaction):
        """Calculate total size of all files in folder that are part of the transaction"""
        total = 0
        # Get all transaction documents that are descendants of this folder
        transaction_docs = TransactionDocument.objects.filter(
            transaction=transaction,
            is_latest=True,
            document__hierarchy_path__contains=str(folder_doc.document.id)
        ).select_related('document')
        
        # Sum up file sizes (only files, not folders)
        for td in transaction_docs:
            if not td.document.is_folder:
                total += td.document.size or 0
        
        return total
    
    # Attach transaction-specific folder size to folder documents
    for doc in documents:
        if doc.document.is_folder:
            doc.transaction_folder_size = calculate_transaction_folder_size(doc, transaction)
    
    # Get document IDs for bulk permission lookup
    document_ids = [td.document.id for td in documents]
    
    # Get effective permissions for each document using the hierarchical model
    document_permissions = {}
    
    for doc_id in document_ids:
        # Get the document object
        doc_obj = next((td.document for td in documents if td.document.id == doc_id), None)
        if doc_obj:
            try:
                permissions = transaction_access.get_effective_document_permissions(doc_obj)
                if permissions:
                    document_permissions[str(doc_id)] = permissions
                    # Force boolean conversion
                    permissions['can_download'] = bool(permissions.get('can_download'))
                    permissions['can_edit'] = bool(permissions.get('can_edit'))
            except Exception as e:
                print(f"ERROR: Exception in get_effective_document_permissions for {doc_obj.document_name}: {str(e)}")
    
    # Attach permissions to each document in the documents queryset
    for doc in documents:
        doc_id = str(doc.document.id)
        calc_permissions = document_permissions.get(doc_id)
        
        if calc_permissions:
            doc.permissions = {
                'can_view': True,
                'can_download': bool(calc_permissions.get('can_download')),
                'can_edit': bool(calc_permissions.get('can_edit')),
                'is_inherited': calc_permissions.get('is_inherited', True),
                'inherited_from_type': calc_permissions.get('inherited_from_type', 'transaction'),
                'inherited_from_name': calc_permissions.get('inherited_from_name', 'Transaction Default')
            }
        else:
            # Fallback to transaction defaults if no specific permissions are found
            doc.permissions = {
                'can_view': True,
                'can_download': bool(transaction_access.can_download),
                'can_edit': bool(transaction_access.can_edit),
                'is_inherited': True,
                'inherited_from_type': 'transaction',
                'inherited_from_name': 'Transaction Default'
            }
    
    # Render the file list container HTML
    context = {
        'transaction': transaction,
        'access': transaction_access,
        'root_documents': documents,
        'current_folder': current_folder,
        'breadcrumbs': breadcrumbs,
    }
    
    # Render only the file list container for AJAX response
    html_content = render_to_string('transactions/investor/transaction-tabs/investor-dataroom-view.html', context)
    
    return HttpResponse(html_content, content_type='text/html')

@login_required(login_url='login')
def investor_transaction_detail(request, pk):
    """
    Investor view for a specific transaction detail page
    """
    # Get the active business profile from session (same pattern as InvestorTransactionDashboardView)
    from core.utils.profile_utils import get_active_business_profile
    user_business_profile = get_active_business_profile(request)
    
    # Fallback to first profile if no active profile is set
    if not user_business_profile:
        user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
    
    investor_profile = user_business_profile.business_profile if user_business_profile else None
    
    # Check if user has an investor profile
    if not user_business_profile or not investor_profile or not investor_profile.is_investor():
        messages.error(request, "You need an investor profile to access transactions.")
        return redirect('investor-transaction-dashboard')
    
    # Get the transaction - but we'll verify access before using it
    transaction = get_object_or_404(Transaction, pk=pk)
    
    # CRITICAL SECURITY CHECK: Verify that the investor has access to this transaction
    transaction_access = TransactionAccess.objects.filter(
        transaction=transaction,
        investor=investor_profile,
        invitation_accepted=True  # Must have accepted invitation
    ).first()
    
    # If no access found, deny access
    if not transaction_access:
        messages.error(request, "You do not have permission to view this transaction.")
        return redirect('investor-transaction-dashboard')
    
    # Handle AJAX requests for folder navigation
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return handle_investor_ajax_folder_request(request, transaction, transaction_access)
    
    # Get current folder from query params
    current_folder_id = request.GET.get('folder')
    current_folder = None
    breadcrumbs = []
    if current_folder_id:
        try:
            current_folder = Document.objects.get(id=current_folder_id, is_folder=True)
            # Build breadcrumb trail
            folder = current_folder
            while folder:
                breadcrumbs.insert(0, folder)
                folder = folder.parent
        except Document.DoesNotExist:
            messages.warning(request, "Folder not found, showing root documents.")

    # --- Enhanced Recursive Search Helper with Path Information ---
    def recursive_transaction_docs_with_paths(transaction_docs, parent_folder, query):
        results = []
        for doc in transaction_docs:
            if doc.document.parent == parent_folder:
                if query.lower() in doc.document.document_name.lower():
                    # Add path information to each result
                    path_parts = []
                    current = doc.document
                    while current:
                        path_parts.insert(0, current.document_name)
                        current = current.parent
                    
                    # Create enhanced document object with path info
                    doc.full_path = ' / '.join(path_parts)
                    doc.parent_path = ' / '.join(path_parts[:-1]) if len(path_parts) > 1 else 'Root'
                    
                    # Build folder hierarchy for navigation
                    doc.folder_hierarchy = []
                    current = doc.document.parent
                    while current:
                        doc.folder_hierarchy.insert(0, {
                            'id': str(current.id),
                            'name': current.document_name
                        })
                        current = current.parent
                    
                    results.append(doc)
                if doc.document.is_folder:
                    results += recursive_transaction_docs_with_paths(transaction_docs, doc.document, query)
        return results

    # --- Search Logic ---
    q = request.GET.get('q', '').strip()
    is_search = bool(q)
    page_obj = None
    
    if is_search:
        # Get all documents for recursive search
        all_documents = TransactionDocument.objects.filter(
            transaction=transaction,
            is_latest=True
        ).select_related('document', 'document__parent').order_by('document__is_folder', 'document__document_name')
        
        # Perform recursive search from current folder (or root if no folder)
        search_results = recursive_transaction_docs_with_paths(all_documents, current_folder, q)
        search_results.sort(
            key=lambda x: (
                not x.document.is_folder,
                x.document.document_name.lower()
            )
        )
        
        # Paginate search results
        paginator = Paginator(search_results, 12)  # 12 items per page for grid layout
        page_number = request.GET.get('page')
        try:
            page_obj = paginator.page(page_number)
        except PageNotAnInteger:
            page_obj = paginator.page(1)
        except EmptyPage:
            page_obj = paginator.page(paginator.num_pages)
        
        documents = page_obj.object_list
        
        # For search results, we need to manually attach permissions
        search_permissions = {}
        search_doc_ids = [doc.document.id for doc in documents]
        
        
        # Get permissions for each document
        for doc_id in search_doc_ids:
            doc_obj = next((td.document for td in documents if td.document.id == doc_id), None)
            if doc_obj:
                permissions = transaction_access.get_effective_document_permissions(doc_obj)
                search_permissions[str(doc_id)] = permissions
                
        # Attach permissions to each document in search results
        for doc in documents:
            doc.permissions = search_permissions.get(str(doc.document.id), {
                'can_view': True,
                'can_download': transaction_access.can_download,
                'can_edit': transaction_access.can_edit,
                'is_inherited': True,
                'inherited_from_type': 'transaction',
                'inherited_from_name': 'Transaction Default'
            })
           
    else:
        # Get transaction documents for current folder only
        documents = TransactionDocument.objects.filter(
            transaction=transaction,
            is_latest=True,  # Only get latest versions
            document__parent=current_folder  # Filter by current folder
        ).select_related('document').order_by('document__is_folder', 'document__document_name')

    # Get all latest documents for this transaction (for other purposes)
    transaction_documents = TransactionDocument.objects.filter(
        transaction=transaction,
        is_latest=True
    ).select_related('document').order_by('document__document_name')
    
    # Calculate folder sizes for transaction documents only
    def calculate_transaction_folder_size(folder_doc, transaction):
        """Calculate total size of all files in folder that are part of the transaction"""
        total = 0
        # Get all transaction documents that are descendants of this folder
        transaction_docs = TransactionDocument.objects.filter(
            transaction=transaction,
            is_latest=True,
            document__hierarchy_path__contains=str(folder_doc.document.id)
        ).select_related('document')
        
        # Sum up file sizes (only files, not folders)
        for td in transaction_docs:
            if not td.document.is_folder:
                total += td.document.size or 0
        
        return total
    
    # Attach transaction-specific folder size to folder documents
    for doc in documents:
        if doc.document.is_folder:
            doc.transaction_folder_size = calculate_transaction_folder_size(doc, transaction)
    
    # Get document IDs for bulk permission lookup
    document_ids = [td.document.id for td in documents]
    print(f"DEBUG: Processing {len(documents)} documents")
    print(f"DEBUG: Document IDs: {document_ids}")
    
    # Verify transaction_access exists and has proper values
    print(f"DEBUG: transaction_access ID: {transaction_access.id}")
    print(f"DEBUG: transaction_access investor: {transaction_access.investor}")
    print(f"DEBUG: transaction_access can_download: {transaction_access.can_download}")
    print(f"DEBUG: transaction_access can_edit: {transaction_access.can_edit}")
    
    # Get effective permissions for each document using the hierarchical model
    document_permissions = {}
    debug_log = []
    
    for doc_id in document_ids:
        # Get the document object
        doc_obj = next((td.document for td in documents if td.document.id == doc_id), None)
        if doc_obj:
            print(f"DEBUG: Processing document {doc_obj.id} ({doc_obj.document_name})")
            
            # Get effective permissions using the hierarchical model
            debug_msg = f"\nDocument: {doc_obj.id} ({doc_obj.document_name})"
            debug_log.append(debug_msg)
            logger.debug(debug_msg)
            
            try:
                permissions = transaction_access.get_effective_document_permissions(doc_obj)
                print(f"DEBUG: get_effective_document_permissions returned: {permissions}")
                print(f"DEBUG: permissions type: {type(permissions)}")
                
                if permissions:
                    document_permissions[str(doc_id)] = permissions
                    
                    # Force boolean conversion
                    permissions['can_download'] = bool(permissions.get('can_download'))
                    permissions['can_edit'] = bool(permissions.get('can_edit'))
                    
                    debug_msg = f"  Permission result: can_download={permissions.get('can_download')} (type: {type(permissions.get('can_download'))}), can_edit={permissions.get('can_edit')}"
                    debug_log.append(debug_msg)
                    logger.debug(debug_msg)
                    
                    debug_msg = f"  Is Inherited: {permissions.get('is_inherited')}, From: {permissions.get('inherited_from_type')} - {permissions.get('inherited_from_name')}"
                    debug_log.append(debug_msg)
                    logger.debug(debug_msg)
                else:
                    print(f"ERROR: get_effective_document_permissions returned None/empty for {doc_obj.document_name}")
            except Exception as e:
                print(f"ERROR: Exception in get_effective_document_permissions for {doc_obj.document_name}: {str(e)}")
                import traceback
                traceback.print_exc()
        else:
            print(f"ERROR: Could not find document object for ID {doc_id}")
    
    print(f"DEBUG: Total calculated permissions: {len(document_permissions)}")
    print(f"DEBUG: document_permissions dict: {document_permissions}")
    
    # Attach permissions to each document in the documents queryset with explicit debugging
    for doc in documents:
        doc_id = str(doc.document.id)
        print(f"DEBUG: Setting permissions for document {doc.document.document_name} (ID: {doc_id})")
        
        # Get calculated permissions if they exist, otherwise use transaction defaults
        calc_permissions = document_permissions.get(doc_id)
        print(f"DEBUG: calc_permissions for {doc.document.document_name}: {calc_permissions}")
        
        if calc_permissions:
            # Create a NEW dict to avoid reference issues and ensure clean boolean types
            doc.permissions = {
                'can_view': True,
                'can_download': bool(calc_permissions.get('can_download')),  # Explicit boolean conversion
                'can_edit': bool(calc_permissions.get('can_edit')),
                'is_inherited': calc_permissions.get('is_inherited', True),
                'inherited_from_type': calc_permissions.get('inherited_from_type', 'transaction'),
                'inherited_from_name': calc_permissions.get('inherited_from_name', 'Transaction Default')
            }
            print(f"DEBUG: Set permissions from calculation for {doc.document.document_name}: {doc.permissions}")
        else:
            # Fallback to transaction defaults if no specific permissions are found
            doc.permissions = {
                'can_view': True,
                'can_download': bool(transaction_access.can_download),  # Explicit boolean conversion
                'can_edit': bool(transaction_access.can_edit),
                'is_inherited': True,
                'inherited_from_type': 'transaction',
                'inherited_from_name': 'Transaction Default'
            }
            print(f"DEBUG: Set fallback permissions for {doc.document.document_name}: {doc.permissions}")
        
        # Final verification
        logger.debug("---------------------------------------------------------")
        logger.debug(f"FINAL DOCUMENT PERMISSIONS: {doc.document.document_name}")
        logger.debug(f"  can_download: {doc.permissions.get('can_download')} (type: {type(doc.permissions.get('can_download'))})")
        logger.debug(f"  can_edit: {doc.permissions.get('can_edit')} (type: {type(doc.permissions.get('can_edit'))})")
        logger.debug(f"  is_inherited: {doc.permissions.get('is_inherited')}")
        logger.debug(f"  inherited_from_type: {doc.permissions.get('inherited_from_type')}")
        logger.debug(f"  inherited_from_name: {doc.permissions.get('inherited_from_name')}")
        logger.debug("---------------------------------------------------------")
    
    # Dummy values for investor_kyc_complete and investor_profile_complete if not defined
    investor_kyc_complete = getattr(request.user, 'has_completed_kyc', True)
    investor_profile_complete = True
    
    # --- Commitment Search and Pagination ---
    commitment_search_query = request.GET.get('commitment_search', '').strip()
    commitment_page_number = request.GET.get('commitment_page', 1)
    
    # Get commitments for this investor only
    investor_commitments = transaction.commitments.filter(
        investor=investor_profile
    ).select_related('investor').order_by('-commitment_date', '-id')
    
    # Apply search filter if provided
    if commitment_search_query:
        from django.db.models import Q
        investor_commitments = investor_commitments.filter(
            Q(amount__icontains=commitment_search_query) |
            Q(notes__icontains=commitment_search_query) |
            Q(commitment_date__icontains=commitment_search_query)
        )
    
    # Paginate commitments (10 per page)
    commitment_paginator = Paginator(investor_commitments, 10)
    try:
        commitment_page_obj = commitment_paginator.page(commitment_page_number)
    except PageNotAnInteger:
        commitment_page_obj = commitment_paginator.page(1)
    except EmptyPage:
        commitment_page_obj = commitment_paginator.page(commitment_paginator.num_pages)
    
    # Add debug_log to context if user is staff
    context = {
        'transaction': transaction,
        'access': transaction_access,
        'root_documents': documents,  # Main documents list
        'documents': documents,       # Also pass as 'documents' for debug section
        'current_folder': current_folder,
        'breadcrumbs': breadcrumbs,
        'investor_kyc_complete': investor_kyc_complete,
        'investor_profile_complete': investor_profile_complete,
        'page_title': transaction.startup.company_name,
        'menu_active': 'investor_transactions',
        'transaction_documents': transaction_documents,
        'is_search': is_search,
        'q': q,
        'page_obj': page_obj,
        'transaction_access': transaction_access,  # Add this for debugging
        # Commitment pagination
        'investor_commitments': commitment_page_obj,
        'commitment_search_query': commitment_search_query,
        'commitment_pagination': {
            'current_page': commitment_page_obj.number,
            'total_pages': commitment_paginator.num_pages,
            'has_previous': commitment_page_obj.has_previous(),
            'has_next': commitment_page_obj.has_next(),
            'previous_page_number': commitment_page_obj.previous_page_number() if commitment_page_obj.has_previous() else None,
            'next_page_number': commitment_page_obj.next_page_number() if commitment_page_obj.has_next() else None,
            'start_index': commitment_page_obj.start_index(),
            'end_index': commitment_page_obj.end_index(),
            'total_items': commitment_paginator.count,
            'page_range': commitment_paginator.page_range,
        },
    }
    
    # Add debug log only for staff users
    if request.user.is_staff:
        context['debug_log'] = '\n'.join(debug_log)
    
    # FINAL VERIFICATION: Check that all documents have permissions set
    print("=== FINAL TEMPLATE VERIFICATION ===")
    for doc in documents:
        if hasattr(doc, 'permissions'):
            print(f"Document {doc.document.document_name} has permissions: {doc.permissions}")
        else:
            print(f"ERROR: Document {doc.document.document_name} does NOT have permissions attribute!")
    print("=== END VERIFICATION ===")
    
    return render(request, 'transactions/investor/detail.html', context)

@login_required(login_url='login')
def investor_transaction_list(request):
    """View function for listing all transactions accessible to the current investor"""
    from django.shortcuts import render
    from core.models import Transaction, UserBusinessProfile

    # Get active business profile for this user
    user_business_profile = UserBusinessProfile.objects.filter(
        user=request.user
    ).select_related('business_profile').first()
    
    # If user has an active investor profile, show transactions they have access to
    if user_business_profile and user_business_profile.business_profile.is_investor():
        transactions = Transaction.objects.filter(
            access_permissions__investor=user_business_profile.business_profile,
            access_permissions__invitation_accepted=True,
            id__isnull=False  # Ensure transaction has a valid ID
        ).distinct()
    else:
        transactions = Transaction.objects.none()
    
    return render(request, 'transactions/investor/list.html', {
        'transactions': transactions,
        'page_title': 'My Transactions',
        'menu_active': 'investor_transactions'
    }) 

@login_required(login_url='login')
def investor_accept_invitation(request, pk):
    """
    Function-based view to handle investor transaction invitation acceptance.
    This replaces the problematic ViewSet approach that was missing the request parameter.
    """
    logger = logging.getLogger(__name__)

    try:
        # Convert pk to int if it's a string (just to be safe)
        if isinstance(pk, str) and pk.isdigit():
            pk = int(pk)

        # Get the transaction
        transaction = get_object_or_404(Transaction, pk=pk)

        # Check permissions (common for both GET and POST requests)
        user_business_profile = get_active_business_profile(request)

        # Check if user has an investor profile
        if not user_business_profile or not user_business_profile.business_profile.is_investor():
            logger.warning(f"User {request.user.email} does not have an investor profile")
            messages.error(request, "You need an investor profile to accept this invitation.")
            return redirect('investor-transaction-dashboard')

        # Check if user has permission to accept invitations (only owners and admins can accept)
        if user_business_profile.role not in [UserBusinessProfile.UserRole.OWNER]:
            role_display = user_business_profile.get_role_display()
            logger.warning(f"User {request.user.email} (role: {role_display}) attempted to accept transaction invitation without permission")
            error_message = f"Only owners can accept transaction invitations. Your current role ({role_display}) does not have permission to accept invitations."
            messages.error(request, error_message)
            return redirect('investor-transaction-dashboard')

        # If this is a GET request, show the accept invitation form
        if request.method == 'GET':
            csrf_token = get_token(request)
            return render(request, 'transactions/investor/accept_invitation.html', {
                'transaction': transaction,
                'csrf_token': csrf_token,
            })

        # Find the pending invitation
        access = TransactionAccess.objects.filter(
            transaction=transaction,
            email=request.user.email,
            invitation_accepted=False
        ).first()

        if not access:
            logger.warning(f"No pending invitation found for user {request.user.email} and transaction {pk}")
            messages.error(request, 'No pending invitation found for this transaction.')
            return redirect('investor-transaction-dashboard')

        # Update access record
        access.investor = user_business_profile.business_profile
        access.invitation_accepted = True
        access.save()

        messages.success(request, 'You have successfully accepted the invitation to this transaction.')
        return redirect('investor-transaction-detail', pk=transaction.pk)

    except Exception as e:
        logger.exception(f"Error in investor_accept_invitation: {str(e)}")
        messages.error(request, f'An error occurred: {str(e)}')
        return redirect('investor-transaction-dashboard') 
