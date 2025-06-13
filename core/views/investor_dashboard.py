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
from django.contrib.auth.decorators import login_required
from django.urls import reverse
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger

from core.models import (
    Transaction, BusinessProfile, TransactionAccess, 
    UserBusinessProfile, TransactionDocument, Document
)

class InvestorStartupDashboardView(LoginRequiredMixin, ListView):
    """View for investors to see all startups that have invited them"""
    template_name = 'investor/startup_list.html'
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
        
        return BusinessProfile.objects.filter(id__in=startup_ids)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = 'Startup Portfolio'
        context['menu_active'] = 'investor_startups'
        return context

class StartupPerformanceDashboardView(LoginRequiredMixin, DetailView):
    """Detailed performance dashboard for a specific startup"""
    template_name = 'investor/startup_performance.html'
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
        context = super().get_context_data(**kwargs)
        startup = self.object
        
        # For demonstration purposes, generate sample data
        # In a real implementation, this would come from actual database records
        
        # 1. Disbursements By Month (histogram data)
        months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        disbursement_data = {
            'labels': months,
            'datasets': [{
                'label': 'Disbursements (USD)',
                'data': [random.randint(10000, 100000) for _ in range(12)],
                'backgroundColor': 'rgba(54, 162, 235, 0.5)',
                'borderColor': 'rgb(54, 162, 235)',
                'borderWidth': 1
            }]
        }
        
        # 2. Average Interest Per Cohort (line graph)
        cohorts = ["2019", "2020", "2021", "2022", "2023"]
        interest_data = {
            'labels': cohorts,
            'datasets': [{
                'label': 'Average Interest Rate (%)',
                'data': [5.2, 4.8, 5.0, 5.5, 6.2],
                'fill': False,
                'borderColor': 'rgb(75, 192, 192)',
                'tension': 0.1
            }]
        }
        
        # 3. Average Term Per Cohort (line graph)
        term_data = {
            'labels': cohorts,
            'datasets': [{
                'label': 'Average Term (Months)',
                'data': [36, 38, 40, 42, 44],
                'fill': False,
                'borderColor': 'rgb(153, 102, 255)',
                'tension': 0.1
            }]
        }
        
        # 4. Loss Per Cohort (line graph)
        loss_data = {
            'labels': cohorts,
            'datasets': [{
                'label': 'Loss Rate (%)',
                'data': [2.1, 1.8, 1.5, 1.2, 0.9],
                'fill': False,
                'borderColor': 'rgb(255, 99, 132)',
                'tension': 0.1
            }]
        }
        
        # Get all transactions with this startup that the investor has access to
        user = self.request.user
        user_business_profile = user.user_business_profiles.select_related('business_profile').first()
        investor_profile = user_business_profile.business_profile
        
        transactions = Transaction.objects.filter(
            startup=startup,
            access_permissions__investor=investor_profile,
            access_permissions__invitation_accepted=True
        ).distinct()
        
        # Safeguard JSON serialization
        try:
            context.update({
                'page_title': f'{startup.company_name} Performance',
                'menu_active': 'investor_startups',
                'disbursement_data': json.dumps(disbursement_data),
                'interest_data': json.dumps(interest_data),
                'term_data': json.dumps(term_data),
                'loss_data': json.dumps(loss_data),
                'transactions': transactions
            })
        except Exception as e:
            print(f"Error serializing chart data: {e}")
            # Provide fallback empty data that won't cause JSON parse errors
            empty_data = json.dumps({
                'labels': [],
                'datasets': [{
                    'label': 'No Data Available',
                    'data': [],
                    'backgroundColor': 'rgba(200, 200, 200, 0.5)',
                    'borderColor': 'rgb(200, 200, 200)',
                }]
            })
            context.update({
                'page_title': f'{startup.company_name} Performance',
                'menu_active': 'investor_startups',
                'disbursement_data': empty_data,
                'interest_data': empty_data,
                'term_data': empty_data,
                'loss_data': empty_data,
                'transactions': transactions,
                'chart_error': str(e)
            })
        
        return context 

@login_required
def investor_transaction_detail(request, pk):
    """
    Investor view for a specific transaction detail page
    """
    # Get the user's business profile first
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
    
    # Dummy values for investor_kyc_complete and investor_profile_complete if not defined
    investor_kyc_complete = getattr(request.user, 'has_completed_kyc', True)
    investor_profile_complete = True
    
    return render(request, 'transactions/investor/detail.html', {
        'transaction': transaction,
        'access': transaction_access,
        'root_documents': documents,  # Now contains documents for current folder or search results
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
    })

@login_required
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
            access_permissions__invitation_accepted=True
        ).distinct()
    else:
        transactions = Transaction.objects.none()
    
    return render(request, 'transactions/investor/list.html', {
        'transactions': transactions,
        'page_title': 'My Transactions',
        'menu_active': 'investor_transactions'
    }) 

@login_required
def investor_accept_invitation(request, pk):
    """
    Function-based view to handle investor transaction invitation acceptance.
    This replaces the problematic ViewSet approach that was missing the request parameter.
    """
    from django.contrib import messages
    from django.shortcuts import redirect, render, get_object_or_404
    from core.models import Transaction, TransactionAccess
    import logging
    
    logger = logging.getLogger(__name__)
    logger.info(f"investor_accept_invitation called with pk={pk}")
    logger.info(f"Request method: {request.method}")
    logger.info(f"User: {request.user.email}")
    logger.info(f"Path: {request.path}")
    
    try:
        # Convert pk to int if it's a string (just to be safe)
        if isinstance(pk, str) and pk.isdigit():
            pk = int(pk)
        
        # Get the transaction
        transaction = get_object_or_404(Transaction, pk=pk)
        logger.info(f"Found transaction: {transaction.id} - {transaction.startup.company_name}")
        
        # If this is a GET request, show the accept invitation form
        if request.method == 'GET':
            from django.middleware.csrf import get_token
            csrf_token = get_token(request)
            logger.info(f"Rendering accept_invitation.html template for transaction {pk}")
            return render(request, 'transactions/investor/accept_invitation.html', {
                'transaction': transaction,
                'csrf_token': csrf_token,
            })
        
        # Get the user's investor business profile
        user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
        
        if not user_business_profile or not user_business_profile.business_profile.is_investor():
            logger.warning(f"User {request.user.email} does not have an investor profile")
            messages.error(request, "You need an investor profile to accept this invitation.")
            return redirect('investor-transaction-dashboard')
        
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
        logger.info(f"Accepting invitation for user {request.user.email} and transaction {pk}")
        access.investor = user_business_profile.business_profile
        access.invitation_accepted = True
        access.save()
        
        messages.success(request, 'You have successfully accepted the invitation to this transaction.')
        return redirect('investor-transaction-detail', pk=transaction.pk)
        
    except Exception as e:
        logger.exception(f"Error in investor_accept_invitation: {str(e)}")
        messages.error(request, f'An error occurred: {str(e)}')
        return redirect('investor-transaction-dashboard') 