import logging
import uuid
import requests
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.contenttypes.models import ContentType
from django.contrib import messages
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.db.models import Q, Count, Exists, OuterRef
from django.http import HttpResponse, Http404, JsonResponse
from django.shortcuts import render, get_object_or_404, redirect
from django.template.loader import render_to_string
from django.urls import reverse, resolve
from django.utils import timezone
from django.template.defaultfilters import filesizeformat
from django import forms
from rest_framework import viewsets, status, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.renderers import JSONRenderer, TemplateHTMLRenderer
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.conf import settings
from datetime import datetime, timedelta
from audit.models import LogEntry
from core.serializers.transaction_serializer import TransactionSerializer
from core.permissions import (
    can_manage_transaction_documents, 
    can_modify_transaction_attributes,
    IsStartupOwner, 
    CanModifyTransactionAttributes
)
from core.utils.document_utils import can_be_converted_to_pdf
from core.utils.ip_utils import get_client_ip
from core.utils.excel_watermark_utils import process_excel_with_watermark
from core.utils.s3_utils import upload_dataroom_file_to_s3, generate_presigned_url
from ..utils.theme import get_theme_context

from django.views.generic import (
    TemplateView, 
    DetailView
)
from core.models import (
    Transaction, 
    TransactionAccess, 
    TransactionDocument, 
    Document, 
    BusinessProfile,
    DocumentVersion, 
    DocumentVersionRequest,
    Favorite,
    DocumentAccess
)
from core.utils.profile_utils import get_active_business_profile
from core.models import UserBusinessProfile

logger = logging.getLogger(__name__)

# Constants
BYTES_PER_GB = 1024 * 1024 * 1024  # 1 GB in bytes

# Helper function to get the latest version number for a document
def get_document_latest_version_number(document, override_version=None):
    """
    Get the latest version number for a document, with optional override.
    
    Args:
        document: The Document instance
        override_version: Optional specific version number to use instead of latest
        
    Returns:
        int: The version number to use
    """
    if override_version is not None:
        # Validate that the override version exists
        if document.versions.filter(version_number=override_version).exists():
            return override_version
        else:
            logger.warning(f"Override version {override_version} does not exist for document {document.id}, using latest")
    
    # Get the latest version number
    latest_version = document.versions.order_by('-version_number').first()
    return latest_version.version_number if latest_version else 1


class TransactionDashboardView(LoginRequiredMixin, TemplateView):
    template_name = 'transactions/landing.html'
    login_url = 'login'

    def dispatch(self, request, *args, **kwargs):
        # Check if user's active profile is an investor
        active_profile_id = request.session.get('active_business_profile_id')
        
        if active_profile_id:
            try:
                # Get the active business profile
                from ..models import UserBusinessProfile
                active_business_profile = UserBusinessProfile.objects.select_related(
                    'business_profile'
                ).get(
                    id=active_profile_id,
                    user=request.user
                )
                
                # If user's active profile is an investor, redirect to investor dashboard
                if active_business_profile.business_profile.is_investor():
                    messages.info(request, "Investor profiles cannot access the startup transaction dashboard. You've been redirected to the investor transaction dashboard.")
                    return redirect('investor-transaction-dashboard')
            except (UserBusinessProfile.DoesNotExist, ValueError, TypeError):
                # If there's an error fetching the profile, continue to the view
                pass
        
        # Handle AJAX requests for pagination
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return self.handle_ajax_request(request)
                
        return super().dispatch(request, *args, **kwargs)
    
    def handle_ajax_request(self, request):
        """Handle AJAX requests for pagination and stats"""
        from django.http import JsonResponse
        from django.core.paginator import Paginator
        from django.db.models import Q
        
        # Check if this is a stats request
        if request.GET.get('stats') == 'true':
            return self.handle_stats_request(request)
        
        user = request.user
        
        # Get user's transactions for the active business profile
        from core.utils.profile_utils import get_active_business_profile
        active_profile = get_active_business_profile(request)
        
        if not active_profile:
            # If no active profile, return empty transactions
            transactions = Transaction.objects.none()
        else:
            # Filter transactions for the active business profile only
            transactions = Transaction.objects.filter(startup=active_profile.business_profile)
        
        # Get search and filter parameters
        search_query = request.GET.get('search', '')
        status_filter = request.GET.get('status', '')
        transaction_type_filter = request.GET.get('transaction_type', '')
        page_number = request.GET.get('page', 1)
        
        # Filter transactions based on search and status
        filtered_transactions = transactions.order_by('-created_at')
        
        if search_query:
            filtered_transactions = filtered_transactions.filter(
                Q(startup__company_name__icontains=search_query) |
                Q(transaction_type__icontains=search_query) |
                Q(custom_transaction_type__icontains=search_query) |
                Q(currency__icontains=search_query)
            )
        
        if status_filter and status_filter != 'all':
            filtered_transactions = filtered_transactions.filter(status=status_filter)
            
        # Filter by transaction type
        if transaction_type_filter and transaction_type_filter != 'all':
            if transaction_type_filter == 'others':
                # For "others", include OTHER type and any custom types
                filtered_transactions = filtered_transactions.filter(transaction_type='OTHER')
            elif transaction_type_filter == 'equity':
                filtered_transactions = filtered_transactions.filter(transaction_type='EQUITY')
            elif transaction_type_filter == 'convertible-debt':
                filtered_transactions = filtered_transactions.filter(transaction_type='CONVERTIBLE_DEBT')
            elif transaction_type_filter == 'venture-debt':
                filtered_transactions = filtered_transactions.filter(transaction_type='VENTURE_DEBT')
            elif transaction_type_filter == 'senior-debt':
                filtered_transactions = filtered_transactions.filter(transaction_type='SENIOR_DEBT')
        
        # Paginate the results
        paginator = Paginator(filtered_transactions, 10)  # 10 items per page
        page_obj = paginator.get_page(page_number)
        
        # Prepare transactions data
        transactions_data = []
        for transaction in page_obj:
            transactions_data.append({
                'id': transaction.id,
                'transaction_type': transaction.transaction_type,
                'custom_transaction_type': transaction.custom_transaction_type,
                'transaction_type_display': transaction.get_transaction_type_display(),
                'target_size': float(transaction.target_size) if transaction.target_size else 0,
                'total_commitment_size': float(transaction.total_commitment_size) if transaction.total_commitment_size else 0,
                'currency': transaction.currency,
                'created_at': transaction.created_at.isoformat(),
                'target_closing_date': transaction.target_closing_date.isoformat() if transaction.target_closing_date else None,
                'status': transaction.status,
                'status_display': transaction.get_status_display(),
            })
        
        pagination_data = {
            'current_page': page_obj.number,
            'total_pages': paginator.num_pages,
            'has_previous': page_obj.has_previous(),
            'has_next': page_obj.has_next(),
            'previous_page_number': page_obj.previous_page_number() if page_obj.has_previous() else None,
            'next_page_number': page_obj.next_page_number() if page_obj.has_next() else None,
            'start_index': page_obj.start_index(),
            'end_index': page_obj.end_index(),
            'total_items': paginator.count,
            'page_range': list(paginator.page_range),
        }
        
        return JsonResponse({
            'transactions': transactions_data,
            'pagination': pagination_data
        })

    def handle_stats_request(self, request):
        """Handle AJAX requests for transaction stats"""
        from core.utils.analytics import get_transaction_analytics_summary, format_large_number
        
        user = request.user
        summary_data = get_transaction_analytics_summary(user, request)
        
        # Calculate total transaction value (only for active transactions)
        consolidated_totals = summary_data.get('consolidated_transaction_totals', {})
        transaction_values_by_currency = summary_data.get('transaction_values_by_currency', {})
        
        total_transaction_value = "0"
        if consolidated_totals:
            if transaction_values_by_currency:
                # Find the currency with the highest original transaction value
                primary_currency = max(transaction_values_by_currency.items(), key=lambda x: x[1])[0]
                primary_value = consolidated_totals.get(primary_currency, 0)
            elif 'USD' in consolidated_totals:
                primary_value = consolidated_totals['USD']
                primary_currency = 'USD'
            else:
                primary_currency = list(consolidated_totals.keys())[0] if consolidated_totals else 'USD'
                primary_value = consolidated_totals.get(primary_currency, 0)
            
            total_transaction_value = f"{format_large_number(primary_value)} {primary_currency}"
        
        return JsonResponse({
            'active_transactions_count': summary_data.get('active_transactions_count', 0),
            'upcoming_closings_count': summary_data.get('upcoming_closings_count', 0),
            'total_transaction_value': total_transaction_value,
        })

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        
        # Import analytics utilities
        from core.utils.analytics import get_monthly_transaction_analytics, get_transaction_analytics_summary, format_large_number
        
        # Get current summary statistics for the active business profile
        summary_data = get_transaction_analytics_summary(user, self.request)
        context.update(summary_data)
        
        # Get consolidated totals (all transactions converted to each major currency)
        consolidated_totals = summary_data.get('consolidated_transaction_totals', {})
        transaction_values_by_currency = summary_data.get('transaction_values_by_currency', {})
        
        # Use consolidated totals for display (shows total value with currency conversion)
        if consolidated_totals:
            # Show consolidated total in the currency with the highest original transaction value
            # This is more intuitive than always showing USD when user has no USD transactions
            if transaction_values_by_currency:
                # Find the currency with the highest original transaction value
                primary_currency = max(transaction_values_by_currency.items(), key=lambda x: x[1])[0]
                primary_value = consolidated_totals.get(primary_currency, 0)
            elif 'USD' in consolidated_totals:
                # Fallback to USD if no original transactions (shouldn't happen)
                primary_value = consolidated_totals['USD']
                primary_currency = 'USD'
            else:
                # Get the first available currency
                primary_currency = list(consolidated_totals.keys())[0]
                primary_value = consolidated_totals[primary_currency]
            
            context['total_transaction_value'] = f"{format_large_number(primary_value)} {primary_currency}"
            context['has_multiple_currencies'] = len(transaction_values_by_currency) > 1
            context['consolidated_totals'] = consolidated_totals
            context['transaction_values_by_currency'] = transaction_values_by_currency
        else:
            context['total_transaction_value'] = "0"
            context['has_multiple_currencies'] = False
            context['consolidated_totals'] = {}
        
        # Get monthly analytics data for charts for the active business profile
        monthly_analytics = get_monthly_transaction_analytics(user, self.request, months=12)
        context['monthly_analytics'] = monthly_analytics
        
        # Add current date for template
        from django.utils import timezone
        context['current_date'] = timezone.now().strftime('%b %d, %Y')
        
        # Get user's transactions for the active business profile
        from core.utils.profile_utils import get_active_business_profile
        active_profile = get_active_business_profile(self.request)
        
        if not active_profile:
            # If no active profile, show empty transactions
            transactions = Transaction.objects.none()
            context['can_modify_transactions'] = False
        else:
            # Filter transactions for the active business profile only
            transactions = Transaction.objects.filter(startup=active_profile.business_profile)
            # Check if user can create/modify transactions (owners, admins, editors can, viewers cannot)
            context['can_modify_transactions'] = can_modify_transaction_attributes(user, active_profile.business_profile)
        
        # Recent transactions
        context['recent_transactions'] = transactions.order_by('-created_at')[:5]
        
        # Implement pagination for the main transactions table
        from django.core.paginator import Paginator
        from django.db.models import Q
        
        # Get search and filter parameters
        search_query = self.request.GET.get('search', '')
        status_filter = self.request.GET.get('status', '')
        transaction_type_filter = self.request.GET.get('transaction_type', '')
        page_number = self.request.GET.get('page', 1)
        
        # Filter transactions based on search and status
        filtered_transactions = transactions.order_by('-created_at')
        
        if search_query:
            filtered_transactions = filtered_transactions.filter(
                Q(startup__company_name__icontains=search_query) |
                Q(transaction_type__icontains=search_query) |
                Q(custom_transaction_type__icontains=search_query) |
                Q(currency__icontains=search_query)
            )
        
        if status_filter and status_filter != 'all':
            filtered_transactions = filtered_transactions.filter(status=status_filter)
            
        # Filter by transaction type
        if transaction_type_filter and transaction_type_filter != 'all':
            if transaction_type_filter == 'others':
                # For "others", include OTHER type and any custom types
                filtered_transactions = filtered_transactions.filter(transaction_type='OTHER')
            elif transaction_type_filter == 'equity':
                filtered_transactions = filtered_transactions.filter(transaction_type='EQUITY')
            elif transaction_type_filter == 'convertible-debt':
                filtered_transactions = filtered_transactions.filter(transaction_type='CONVERTIBLE_DEBT')
            elif transaction_type_filter == 'venture-debt':
                filtered_transactions = filtered_transactions.filter(transaction_type='VENTURE_DEBT')
            elif transaction_type_filter == 'senior-debt':
                filtered_transactions = filtered_transactions.filter(transaction_type='SENIOR_DEBT')
        
        # Paginate the results
        paginator = Paginator(filtered_transactions, 10)  # 10 items per page
        page_obj = paginator.get_page(page_number)
        
        # For regular page requests, add pagination context
        context['transactions'] = page_obj
        context['pagination'] = {
            'current_page': page_obj.number,
            'total_pages': paginator.num_pages,
            'has_previous': page_obj.has_previous(),
            'has_next': page_obj.has_next(),
            'previous_page_number': page_obj.previous_page_number() if page_obj.has_previous() else None,
            'next_page_number': page_obj.next_page_number() if page_obj.has_next() else None,
            'start_index': page_obj.start_index(),
            'end_index': page_obj.end_index(),
            'total_items': paginator.count,
            'page_range': list(paginator.page_range),
        }
        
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
        
        # Add transaction choices for the modal
        context['transaction_type_choices'] = Transaction.TRANSACTION_TYPE_CHOICES
        context['currency_choices'] = Transaction.CURRENCY_CHOICES
        
        # Add search and filter context
        context['search_query'] = search_query
        context['status_filter'] = status_filter
        context['transaction_type_filter'] = transaction_type_filter
        
        # Add status options for dropdown
        context['status_options'] = [
            {'value': 'all', 'text': 'All Status'},
            {'value': 'ACTIVE', 'text': 'Active'},
            {'value': 'ARCHIVED', 'text': 'Archived'},
            {'value': 'COMPLETED', 'text': 'Completed'},
        ]
        
        return context

class TransactionViewSet(LoginRequiredMixin, viewsets.ModelViewSet):
    serializer_class = TransactionSerializer
    permission_classes = [permissions.IsAuthenticated, CanModifyTransactionAttributes]
    template_name = 'transactions/form.html'
    list_template_name = 'transactions/list.html'
    login_url = 'login'
    renderer_classes = [JSONRenderer, TemplateHTMLRenderer]
    
    def get_object(self):
        """
        Override get_object to handle the case where a transaction with the ID doesn't exist
        """
        queryset = self.filter_queryset(self.get_queryset())
        
        pk = self.kwargs.get('pk')
        if not pk:
            raise Http404("No transaction ID provided")
            
        try:
            # Get the single item from the filtered queryset
            obj = queryset.get(pk=pk)
            return obj
        except (Transaction.DoesNotExist, ValueError):
            # If the object doesn't exist or pk is invalid, render 404 page
            raise Http404(f"No Transaction found matching the ID '{pk}'")
    
    def dispatch(self, request, *args, **kwargs):
        from django.http import Http404
        try:
            # First, check if user is authenticated - if not, let LoginRequiredMixin handle it
            if not request.user.is_authenticated:
                return super().dispatch(request, *args, **kwargs)
                
            # Check if user's active profile is an investor
            active_profile_id = request.session.get('active_business_profile_id')
            
            if active_profile_id:
                try:
                    # Get the active business profile
                    from ..models import UserBusinessProfile
                    active_business_profile = UserBusinessProfile.objects.select_related(
                        'business_profile'
                    ).get(
                        id=active_profile_id,
                        user=request.user
                    )
                    
                    # If user's active profile is an investor, redirect to investor dashboard
                    if active_business_profile.business_profile.is_investor():
                        messages.info(request, "Investor profiles cannot access the startup transaction pages. You've been redirected to the investor transaction dashboard.")
                        return redirect('investor-transaction-dashboard')
                except (UserBusinessProfile.DoesNotExist, ValueError, TypeError):
                    # If there's an error fetching the profile, continue to the view
                    pass
            
            # Validate pk if this is a detail action
            pk = kwargs.get('pk')
            # Check if action exists, and if not, determine if it's a list/create action based on request method and pk
            action = getattr(self, 'action', None)
            is_list_or_create = action in ['list', 'create'] if action else (request.method == 'GET' and not pk) or (request.method == 'POST' and not pk)
            
            if pk and not is_list_or_create:
                try:
                    # Check if transaction exists and user has access to it
                    # This will raise Transaction.DoesNotExist if not found
                    transaction = self.get_queryset().get(pk=pk)
                except (Transaction.DoesNotExist, ValueError):
                    # If transaction doesn't exist or pk is invalid, render 404 page for HTML
                    # or return a 404 response for API
                    if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                        messages.error(request, f"Transaction with ID {pk} not found.")
                        return render(request, '404.html', status=404)
                    # Remove the local import since we now have it at the module level
                    raise Http404(f"No Transaction found matching the ID '{pk}'")
                    
            return super().dispatch(request, *args, **kwargs)
            
        except Http404:
            # Explicitly handle Http404
            if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                from django.shortcuts import render
                return render(request, '404.html', status=404)
            # For API requests, DRF will convert this to a proper 404 response
            raise
    
    def get_queryset(self):
        """
        Filter transactions based on user's access to the currently active business profile.
        Shows transactions for the active startup where the user has any role (owner, admin, editor, viewer).
        """
        user = self.request.user
        
        # Get the active business profile from session
        from core.utils.profile_utils import get_active_business_profile
        active_profile = get_active_business_profile(self.request)
        
        if not active_profile:
            # If no active profile, return empty queryset
            return Transaction.objects.none()
        
        # Filter transactions for the active business profile only
        queryset = Transaction.objects.filter(
            startup=active_profile.business_profile
        ).order_by('-created_at')
        
        return queryset.select_related('startup')  # Add select_related to optimize query
    
    def get_renderer_context(self):
        context = super().get_renderer_context()
        if hasattr(self.request, 'accepted_renderer') and isinstance(self.request.accepted_renderer, TemplateHTMLRenderer):
            context['page_title'] = 'Transactions'
            context['menu_active'] = 'transactions'
        return context
    
    def perform_create(self, serializer):
        from ..models import UserBusinessProfile
        from rest_framework.exceptions import PermissionDenied
        
        # Get user's active business profile from session
        active_profile_id = self.request.session.get('active_business_profile_id')
        
        if not active_profile_id:
            raise PermissionDenied("No active business profile found. Please select a startup profile.")
        
        try:
            active_business_profile = UserBusinessProfile.objects.select_related(
                'business_profile'
            ).get(
                id=active_profile_id,
                user=self.request.user
            )
            startup = active_business_profile.business_profile
        except (UserBusinessProfile.DoesNotExist, ValueError, TypeError):
            raise PermissionDenied("Invalid business profile. Please select a valid startup profile.")
        
        # Verify user has owner, admin, or editor role for the active business profile
        if active_business_profile.role not in [
            UserBusinessProfile.UserRole.OWNER,
            UserBusinessProfile.UserRole.ADMIN,
            UserBusinessProfile.UserRole.EDITOR
        ]:
            raise PermissionDenied("You don't have permission to create transactions. Only owners, admins, and editors can create transactions.")
        
        serializer.save(owner=self.request.user, startup=startup)
    
    def list(self, request, *args, **kwargs):
        if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
            transactions = self.get_queryset()

            context = {
                'transactions': transactions,
                'page_title': 'Transactions',
                'menu_active': 'transactions',
                'transaction_type_choices': Transaction.TRANSACTION_TYPE_CHOICES,
                'currency_choices': Transaction.CURRENCY_CHOICES,
            }

            return render(request, self.list_template_name, context)
        return super().list(request, *args, **kwargs)
    
    def create(self, request, *args, **kwargs):
        # Handle AJAX requests from the modal
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            try:
                # Get user's active business profile (startup)
                from ..models import UserBusinessProfile
                active_profile_id = request.session.get('active_business_profile_id')
                
                if not active_profile_id:
                    return JsonResponse({'success': False, 'error': 'No active business profile found. Please select a startup profile.'})
                
                try:
                    active_business_profile = UserBusinessProfile.objects.select_related(
                        'business_profile'
                    ).get(
                        id=active_profile_id,
                        user=request.user
                    )
                    startup = active_business_profile.business_profile
                except (UserBusinessProfile.DoesNotExist, ValueError, TypeError):
                    return JsonResponse({'success': False, 'error': 'Invalid business profile. Please select a valid startup profile.'})
                
                # Check if user has permission to create transactions (owners, admins, editors only - not viewers)
                if not can_modify_transaction_attributes(request.user, startup):
                    return JsonResponse({'success': False, 'error': 'You do not have permission to create transactions. Only owners, admins, and editors can create transactions.'}, status=403)
                
                # Validate required fields
                required_fields = ['transaction_type', 'currency', 'target_size', 'target_closing_date']
                missing_fields = []
                
                for field in required_fields:
                    if not request.POST.get(field):
                        missing_fields.append(field.replace('_', ' ').title())
                
                if missing_fields:
                    return JsonResponse({
                        'success': False, 
                        'error': f'Missing required fields: {", ".join(missing_fields)}'
                    })
                
                # Validate transaction type
                valid_transaction_types = [choice[0] for choice in Transaction.TRANSACTION_TYPE_CHOICES]
                if request.POST.get('transaction_type') not in valid_transaction_types:
                    return JsonResponse({
                        'success': False, 
                        'error': 'Invalid transaction type selected'
                    })
                
                # Validate currency
                valid_currencies = [choice[0] for choice in Transaction.CURRENCY_CHOICES]
                if request.POST.get('currency') not in valid_currencies:
                    return JsonResponse({
                        'success': False, 
                        'error': 'Invalid currency selected'
                    })
                
                # Validate numeric fields
                try:
                    target_size = float(request.POST.get('target_size'))
                    
                    if target_size <= 0:
                        return JsonResponse({
                            'success': False, 
                            'error': 'Target size must be greater than zero'
                        })
                        
                except (ValueError, TypeError):
                    return JsonResponse({
                        'success': False, 
                        'error': 'Invalid numeric value for target size'
                    })
                
                # Validate date
                from datetime import date
                try:
                    target_closing_date = date.fromisoformat(request.POST.get('target_closing_date'))
                    if target_closing_date < date.today():
                        return JsonResponse({
                            'success': False, 
                            'error': 'Target closing date cannot be in the past'
                        })
                except (ValueError, TypeError):
                    return JsonResponse({
                        'success': False, 
                        'error': 'Invalid date format for target closing date'
                    })
                
                # Get user's active business profile (startup)
                from ..models import UserBusinessProfile
                active_profile_id = request.session.get('active_business_profile_id')
                
                if not active_profile_id:
                    return JsonResponse({'success': False, 'error': 'No active business profile found. Please select a startup profile.'})
                
                try:
                    active_business_profile = UserBusinessProfile.objects.select_related(
                        'business_profile'
                    ).get(
                        id=active_profile_id,
                        user=request.user
                    )
                    startup = active_business_profile.business_profile
                except (UserBusinessProfile.DoesNotExist, ValueError, TypeError):
                    return JsonResponse({'success': False, 'error': 'Invalid business profile. Please select a valid startup profile.'})
                
                # Check if user has permission to create transactions
                if not can_modify_transaction_attributes(request.user, startup):
                    return JsonResponse(
                        {
                            'success': False,
                            'error': 'You do not have permission to create transactions. Only owners, admins, and editors can create transactions.'
                        },
                        status=403
                    )
                
                # Check subscription limits before creating transaction
                from ..models import Subscription
                try:
                    subscription = startup.subscription
                    can_add, message = subscription.can_add_transaction()
                    if not can_add:
                        return JsonResponse({
                            'success': False, 
                            'error': message,
                            'action': 'upgrade_required',
                            'upgrade_url': '/subscription/'
                        })
                except Subscription.DoesNotExist:
                    return JsonResponse({
                        'success': False, 
                        'error': 'No active subscription found. Please subscribe to create transactions.',
                        'action': 'subscribe_required',
                        'upgrade_url': '/subscription/'
                    })
                
                # Create transaction with form data
                transaction = Transaction.objects.create(
                    owner=request.user,
                    startup=startup,
                    transaction_type=request.POST.get('transaction_type'),
                    custom_transaction_type=request.POST.get('custom_transaction_type', ''),
                    currency=request.POST.get('currency'),
                    target_size=target_size,
                    target_closing_date=target_closing_date,
                    status='ACTIVE'
                )
                
                # Update usage tracking
                try:
                    subscription.update_usage('transaction_created')
                except Exception:
                    pass
                
                return JsonResponse({'success': True, 'message': 'Transaction created successfully!'})
                
            except Exception as e:
                return JsonResponse({'success': False, 'error': f'Failed to create transaction: {str(e)}'})
        
        # Handle HTML form requests
        if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
            form = TransactionForm(request.POST or None, user=request.user)
            if request.method == 'POST' and form.is_valid():
                # Check subscription limits before creating transaction
                from core.utils.profile_utils import get_active_business_profile
                from core.models import Subscription
                
                business_profile = get_active_business_profile(request)
                if business_profile:
                    try:
                        actual_business_profile = business_profile.business_profile
                        subscription = actual_business_profile.subscription
                        
                        # Check transaction limit
                        can_add, message = subscription.can_add_transaction()
                        if not can_add:
                            # Add a clear non-field error and a toast message
                            from django.forms import ValidationError
                            form.add_error(None, message)
                            messages.error(request, f"{message}. Upgrade your plan to create more transactions.")
                            return render(request, self.template_name, {
                                'form': form,
                                'page_title': 'Create Transaction',
                                'menu_active': 'transactions'
                            })
                    except Subscription.DoesNotExist:
                        messages.error(request, 'No active subscription found. Please subscribe to create transactions.')
                        return redirect('subscription_management')
                
                transaction = form.save(commit=False)
                transaction.owner = request.user
                transaction.save()
                
                # Update usage tracking
                if business_profile:
                    try:
                        actual_business_profile = business_profile.business_profile
                        subscription = actual_business_profile.subscription
                        subscription.update_usage('transaction_created')
                    except Subscription.DoesNotExist:
                        pass
                
                messages.success(request, 'Transaction created successfully.')
                return redirect('transaction-list')
            return render(request, self.template_name, {
                'form': form,
                'page_title': 'Create Transaction',
                'menu_active': 'transactions',
                'transaction_type_choices': Transaction.TRANSACTION_TYPE_CHOICES,
                'currency_choices': Transaction.CURRENCY_CHOICES,
            })
        # For API clients (JSON renderer), enforce limits as 403 with details
        if request.accepts('application/json'):
            from core.utils.profile_utils import get_active_business_profile
            from core.models import Subscription
            business_profile = get_active_business_profile(request)
            if business_profile:
                try:
                    subscription = business_profile.business_profile.subscription
                    can_add, message = subscription.can_add_transaction()
                    if not can_add:
                        from rest_framework.response import Response
                        from rest_framework import status
                        return Response({
                            'error': message,
                            'action': 'upgrade_required',
                            'upgrade_url': '/subscription/'
                        }, status=status.HTTP_403_FORBIDDEN)
                except Subscription.DoesNotExist:
                    from rest_framework.response import Response
                    from rest_framework import status
                    return Response({
                        'error': 'No active subscription found. Please subscribe to create transactions.',
                        'action': 'subscribe_required',
                        'upgrade_url': '/subscription/'
                    }, status=status.HTTP_403_FORBIDDEN)
        return super().create(request, *args, **kwargs)
    
    
    def retrieve(self, request, *args, **kwargs):
        """Override retrieve to handle AJAX requests for getting transaction data"""
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            try:
                transaction = self.get_object()
                
                # Check if user has permission to view this transaction
                has_permission = (
                    transaction.owner == request.user or
                    can_modify_transaction_attributes(request.user, transaction.startup)
                )
                
                if not has_permission:
                    return JsonResponse({'success': False, 'error': 'You do not have permission to view this transaction.'}, status=403)
                
                # Return transaction data in the format expected by the modal
                transaction_data = {
                    'id': transaction.id,
                    'transaction_type': transaction.transaction_type,
                    'custom_transaction_type': transaction.custom_transaction_type or '',
                    'currency': transaction.currency,
                    'target_size': float(transaction.target_size),
                    'target_closing_date': transaction.target_closing_date.strftime('%Y-%m-%d'),
                    'startup': {
                        'id': transaction.startup.id,
                        'company_name': transaction.startup.company_name
                    }
                }
                
                return JsonResponse({'success': True, 'transaction': transaction_data})
                
            except Exception as e:
                return JsonResponse({'success': False, 'error': f'Failed to retrieve transaction: {str(e)}'}, status=500)
        
        return super().retrieve(request, *args, **kwargs)
    
    def update(self, request, *args, **kwargs):
        """Override update to handle AJAX requests from the modal"""
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            try:
                transaction = self.get_object()
                
                # Check if transaction is completed
                if transaction.status == 'COMPLETED':
                    return JsonResponse({'success': False, 'error': 'Cannot edit completed transactions. Completed transactions are locked and cannot be modified.'}, status=403)
                
                # Check if user can modify transaction attributes (owner or admin)
                has_permission = (
                    transaction.owner == request.user or
                    can_modify_transaction_attributes(request.user, transaction.startup)
                )
                
                if not has_permission:
                    return JsonResponse({'success': False, 'error': 'You do not have permission to edit transaction attributes. Only owners and admins can modify transaction details.'}, status=403)
                
                # Validate required fields
                required_fields = ['transaction_type', 'currency', 'target_size', 'target_closing_date']
                missing_fields = []
                
                for field in required_fields:
                    if not request.POST.get(field):
                        missing_fields.append(field.replace('_', ' ').title())
                
                if missing_fields:
                    return JsonResponse({
                        'success': False, 
                        'error': f'Missing required fields: {", ".join(missing_fields)}'
                    })
                
                # Validate transaction type
                valid_transaction_types = [choice[0] for choice in Transaction.TRANSACTION_TYPE_CHOICES]
                if request.POST.get('transaction_type') not in valid_transaction_types:
                    return JsonResponse({
                        'success': False, 
                        'error': 'Invalid transaction type selected'
                    })
                
                # Validate currency
                valid_currencies = [choice[0] for choice in Transaction.CURRENCY_CHOICES]
                if request.POST.get('currency') not in valid_currencies:
                    return JsonResponse({
                        'success': False, 
                        'error': 'Invalid currency selected'
                    })
                
                # Validate numeric fields
                try:
                    target_size = float(request.POST.get('target_size'))
                    
                    if target_size <= 0:
                        return JsonResponse({
                            'success': False, 
                            'error': 'Target size must be greater than zero'
                        })
                        
                except (ValueError, TypeError):
                    return JsonResponse({
                        'success': False, 
                        'error': 'Invalid numeric value for target size'
                    })
                
                # Validate date
                from datetime import date
                try:
                    target_closing_date = date.fromisoformat(request.POST.get('target_closing_date'))
                    if target_closing_date < date.today():
                        return JsonResponse({
                            'success': False, 
                            'error': 'Target closing date cannot be in the past'
                        })
                except (ValueError, TypeError):
                    return JsonResponse({
                        'success': False, 
                        'error': 'Invalid date format for target closing date'
                    })
                
                # Update transaction
                transaction.transaction_type = request.POST.get('transaction_type')
                transaction.custom_transaction_type = request.POST.get('custom_transaction_type', '')
                transaction.currency = request.POST.get('currency')
                transaction.target_size = target_size
                transaction.target_closing_date = target_closing_date
                transaction.save()
                
                return JsonResponse({'success': True, 'message': 'Transaction updated successfully!'})
                
            except Exception as e:
                return JsonResponse({'success': False, 'error': f'Failed to update transaction: {str(e)}'}, status=500)
        
        # Handle HTML form requests
        if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
            try:
                transaction = self.get_object()
                
                # Check if transaction is completed
                if transaction.status == 'COMPLETED':
                    messages.error(request, 'Cannot edit completed transactions. Completed transactions are locked and cannot be modified.')
                    return redirect('transaction-detail', pk=transaction.id)
                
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
        # For API requests, also check if transaction is completed
        transaction = self.get_object()
        if transaction.status == 'COMPLETED':
            return Response({'error': 'Cannot edit completed transactions. Completed transactions are locked and cannot be modified.'}, status=status.HTTP_403_FORBIDDEN)
        
        return super().update(request, *args, **kwargs)
    
    @action(detail=True, methods=['post'])
    def activate(self, request, pk=None):
        transaction = self.get_object()
        
        # Check if user has permission to unarchive transactions (owners, admins, editors only - not viewers)
        if not can_modify_transaction_attributes(request.user, transaction.startup):
            if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, 'You do not have permission to unarchive transactions. Only owners, admins, and editors can unarchive transactions.')
                return redirect('transaction-list')
            return Response({'error': 'You do not have permission to unarchive transactions. Only owners, admins, and editors can unarchive transactions.'}, status=status.HTTP_403_FORBIDDEN)
        
        # Check if transaction is completed
        if transaction.status == 'COMPLETED':
            if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, 'Cannot reactivate completed transactions. Completed transactions are permanently closed.')
                return redirect('transaction-list')
            return Response({'error': 'Cannot reactivate completed transactions'}, status=status.HTTP_403_FORBIDDEN)
        
        transaction.status = 'ACTIVE'
        transaction.save()
        if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
            messages.success(request, 'Transaction activated successfully.')
            return redirect('transaction-list')
        return Response({'status': 'transaction activated'})
    
    @action(detail=True, methods=['post'])
    def deactivate(self, request, pk=None):
        transaction = self.get_object()
        
        # Check if user has permission to archive transactions (owners, admins, editors only - not viewers)
        if not can_modify_transaction_attributes(request.user, transaction.startup):
            if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, 'You do not have permission to archive transactions. Only owners, admins, and editors can archive transactions.')
                return redirect('transaction-list')
            return Response({'error': 'You do not have permission to archive transactions. Only owners, admins, and editors can archive transactions.'}, status=status.HTTP_403_FORBIDDEN)
        
        # Check if transaction is completed
        if transaction.status == 'COMPLETED':
            if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, 'Cannot archive completed transactions. Completed transactions are permanently closed.')
                return redirect('transaction-list')
            return Response({'error': 'Cannot archive completed transactions'}, status=status.HTTP_403_FORBIDDEN)
        
        transaction.status = 'ARCHIVED'
        transaction.save()
        if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
            messages.success(request, 'Transaction deactivated successfully.')
            return redirect('transaction-list')
        return Response({'status': 'transaction deactivated'})

    @action(detail=True, methods=['post'])
    def complete(self, request, pk=None):
        """Mark transaction as completed - only startup owners can do this"""
        transaction = self.get_object()
        
        # Only transaction owner can complete it
        if transaction.owner != request.user:
            if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, 'Only the transaction owner can mark it as completed.')
                return redirect('transaction-detail', pk=transaction.pk)
            return Response({'error': 'Only the transaction owner can complete transactions'}, status=status.HTTP_403_FORBIDDEN)
        
        # Can only complete ACTIVE transactions
        if transaction.status != 'ACTIVE':
            if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, 'Only active transactions can be marked as completed.')
                return redirect('transaction-detail', pk=transaction.pk)
            return Response({'error': 'Only active transactions can be completed'}, status=status.HTTP_400_BAD_REQUEST)
        
        transaction.status = 'COMPLETED'
        transaction.save()
        
        if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
            messages.success(request, 'Transaction has been marked as completed.')
            return redirect('transaction-detail', pk=transaction.pk)
        return Response({'status': 'transaction completed'})

    @action(detail=True, methods=['post'])
    def add_documents(self, request, pk=None):
        """Add documents from general dataroom to transaction dataroom"""
        transaction = self.get_object()
        
        # Check if user can manage transaction documents (owners, admins, editors)
        if not (transaction.owner == request.user or can_manage_transaction_documents(request.user, transaction.startup)):
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'error': 'Permission denied'}, status=403)
            messages.error(request, 'You do not have permission to add documents to this transaction.')
            return redirect('transaction-detail', pk=transaction.pk)
        
        # Check if transaction is completed
        if transaction.status == 'COMPLETED':
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'error': 'Cannot add documents to completed transactions'}, status=403)
            messages.error(request, 'Cannot add documents to completed transactions.')
            return redirect('transaction-detail', pk=transaction.pk)
        
        document_ids = request.POST.getlist('document_ids')
        current_folder = request.POST.get('current_folder')
        
        if not document_ids:
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'error': 'No items selected'}, status=400)
            messages.error(request, 'No items selected.')
            return redirect('transaction-detail', pk=transaction.pk)
        
        # Get documents and folders from general dataroom
        items = Document.objects.filter(
            id__in=document_ids,
            dataroom__business_profile=transaction.startup
        )
        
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
            
            # First add grandparent folders recursively
            add_parent_folders(document.parent)
            
            # Now add this parent folder if not already added
            if not TransactionDocument.objects.filter(
                transaction=transaction,
                document=document.parent
            ).exists() and document.parent.id not in processed_ids:
                # Get the version to use (latest by default, unless overridden)
                version_to_use = get_document_latest_version_number(
                    document.parent, 
                    request.POST.get('version_override')
                )
                TransactionDocument.objects.create(
                    transaction=transaction,
                    document=document.parent,
                    uploaded_by=request.user,
                    version=version_to_use,
                    is_latest=True
                )
                added_count += 1
                processed_ids.add(document.parent.id)

        def add_folder_recursively(folder):
            """Helper function to recursively add a folder and all its contents"""
            nonlocal added_count
            
            # Add the folder itself if not already added
            if not TransactionDocument.objects.filter(
                transaction=transaction,
                document=folder
            ).exists() and folder.id not in processed_ids:
                # Get the version to use (latest by default, unless overridden)
                version_to_use = get_document_latest_version_number(
                    folder, 
                    request.POST.get('version_override')
                )
                TransactionDocument.objects.create(
                    transaction=transaction,
                    document=folder,
                    uploaded_by=request.user,
                    version=version_to_use,
                    is_latest=True
                )
                added_count += 1
                processed_ids.add(folder.id)
            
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
                    ).exists() and child.document_path not in processed_paths and child.id not in processed_ids:
                        # Get the version to use (latest by default, unless overridden)
                        version_to_use = get_document_latest_version_number(
                            child, 
                            request.POST.get('version_override')
                        )
                        TransactionDocument.objects.create(
                            transaction=transaction,
                            document=child,
                            uploaded_by=request.user,
                            version=version_to_use,
                            is_latest=True
                        )
                        added_count += 1
                        processed_paths.add(child.document_path)
                        processed_ids.add(child.id)
        
        # First we need to ensure all parent folders are added for each selected document
        for item in items:
            if not item.is_folder:
                # For regular documents, add all parent folders first
                add_parent_folders(item)
        
        # Now process each selected item
        for item in items:
            if item.is_folder:
                add_folder_recursively(item)
            else:
                # Regular document
                if not TransactionDocument.objects.filter(
                    transaction=transaction,
                    document=item
                ).exists() and item.document_path not in processed_paths and item.id not in processed_ids:
                    # Get the version to use (latest by default, unless overridden)
                    version_to_use = get_document_latest_version_number(
                        item, 
                        request.POST.get('version_override')
                    )
                    TransactionDocument.objects.create(
                        transaction=transaction,
                        document=item,
                        uploaded_by=request.user,
                        version=version_to_use,
                        is_latest=True
                    )
                    added_count += 1
                    processed_paths.add(item.document_path)
                    processed_ids.add(item.id)
        
        
        # Handle AJAX requests
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            if added_count > 0:
                return JsonResponse({
                    'success': True,
                    'message': f'{added_count} item(s) added to transaction successfully.',
                    'added_count': added_count
                })
            else:
                return JsonResponse({
                    'success': True,
                    'message': 'Selected items were already in the transaction.',
                    'added_count': 0
                })
        
        # Handle regular form submissions
        if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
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
        

        # Check if user can manage transaction documents (owners, admins, editors)
        if not (transaction.owner == request.user or can_manage_transaction_documents(request.user, transaction.startup)):
            if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, 'You do not have permission to upload documents to this transaction.')
                return redirect('transaction-detail', pk=transaction.pk)
            return Response({'error': 'Permission denied'}, status=status.HTTP_403_FORBIDDEN)
        
        # Check if transaction is completed
        if transaction.status == 'COMPLETED':
            if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, 'Cannot upload documents to completed transactions.')
                return redirect('transaction-detail', pk=transaction.pk)
            return Response({'error': 'Cannot upload documents to completed transactions'}, status=status.HTTP_403_FORBIDDEN)
        
        # Get target folder
        target_folder_id = request.POST.get('target_folder', '')
        target_folder = None
        
        if target_folder_id:
            try:
                target_folder = Document.objects.get(
                    id=target_folder_id,
                    is_folder=True,
                    dataroom__business_profile=transaction.startup
                )
            except Document.DoesNotExist:
                logger.error(f"Target folder {target_folder_id} not found")
                if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                    messages.error(request, 'Selected folder not found.')
                    return redirect('transaction-detail', pk=transaction.pk)
                return Response({'error': 'Selected folder not found'}, status=status.HTTP_400_BAD_REQUEST)
        
        # Handle uploaded files
        files = request.FILES.getlist('files')
        
        if not files:
            if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, 'No files were uploaded.')
                return redirect('transaction-detail', pk=transaction.pk)
            return Response({'error': 'No files were uploaded'}, status=status.HTTP_400_BAD_REQUEST)
        
        # Process the files
        dataroom = transaction.startup.dataroom
        business_profile = transaction.startup
        added_count = 0
        uploaded_files = []
        failed_files = []
        
        # Import required utilities
        from core.utils.document_utils import get_mime_type_from_file
        
        for file in files:
            try:
                # Check if file size exceeds the dataroom's max_file_size
                try:
                    effective_max_size = dataroom.get_effective_max_file_size()
                    if file.size > effective_max_size:
                        error_msg = f'File {file.name} exceeds the maximum allowed size of {filesizeformat(effective_max_size)}'
                        failed_files.append({'name': file.name, 'error': error_msg})
                        logger.warning(f"File {file.name} exceeds maximum size")
                        continue
                except (AttributeError, TypeError) as e:
                    error_msg = f'Invalid file size for {file.name}'
                    failed_files.append({'name': file.name, 'error': error_msg})
                    continue
                
                # Check if the upload would exceed the dataroom effective storage limit
                file_size = file.size
                current_storage = dataroom.used_storage
                storage_limit = dataroom.get_effective_storage_limit()
                
                # Check for existing document in the target folder
                existing_document = None
                if target_folder:
                    existing_document = Document.objects.filter(
                        dataroom=dataroom,
                        document_name__iexact=file.name,
                        parent=target_folder,
                        is_folder=False
                    ).first()
                else:
                    existing_document = Document.objects.filter(
                        dataroom=dataroom,
                        document_name__iexact=file.name,
                        parent=None,
                        is_folder=False
                    ).first()
                
                # Calculate net new size
                if existing_document and existing_document.size:
                    net_new_size = file_size - existing_document.size
                    if net_new_size < 0:
                        net_new_size = 0
                else:
                    net_new_size = file_size
                
                if current_storage + net_new_size > storage_limit:
                    logger.warning(f"[UPLOAD] Upload of {file.name} would exceed storage limit for dataroom {dataroom.id}")
                    current_gb = current_storage / BYTES_PER_GB
                    limit_gb = storage_limit / BYTES_PER_GB
                    remaining_gb = (storage_limit - current_storage) / BYTES_PER_GB
                    error_msg = f'Upload of {file.name} would exceed your dataroom storage limit of {limit_gb:.2f} GB. You currently have {current_gb:.2f} GB used with only {remaining_gb:.2f} GB remaining.'
                    failed_files.append({'name': file.name, 'error': error_msg})
                    continue
                
                # Use the centralized utility to get the document type
                document_type = get_mime_type_from_file(file)
                
                # Calculate target document path
                if target_folder:
                    target_document_path = target_folder.document_path
                    if not target_document_path.endswith('/'):
                        target_document_path += '/'
                else:
                    target_document_path = '/'
                
                # Upload file to S3 first
                success, s3_url = upload_dataroom_file_to_s3(
                    file,
                    business_profile.user_profile_type,
                    str(business_profile.id),
                    str(dataroom.id),
                    target_document_path
                )
                
                if not success:
                    logger.error(f"Failed to upload file {file.name} to S3: {s3_url}")
                    failed_files.append({'name': file.name, 'error': f'Failed to upload file: {s3_url}'})
                    continue
                
                # If an existing document is found in the target folder, create a new version
                if existing_document:
                    # Check if the document types match
                    if document_type != existing_document.document_type:
                        error_msg = f'New version of {file.name} must be the same file type as the original document'
                        failed_files.append({'name': file.name, 'error': error_msg})
                        logger.warning(f'New version of {file.name} must be the same file type as the original document')
                        continue
                    
                    # Check if user has permission to upload new versions
                    is_owner = existing_document.owner == request.user
                    has_direct_access = DocumentAccess.objects.filter(
                        document=existing_document,
                        access_granted_user=request.user,
                        can_edit=True
                    ).exists()
                    has_role_permission = can_manage_transaction_documents(request.user, transaction.startup)
                    
                    if not (is_owner or has_direct_access or has_role_permission):
                        error_msg = f"You don't have permission to update {file.name}. Only Owners, Admins, and Editors can upload new versions."
                        failed_files.append({'name': file.name, 'error': error_msg})
                        logger.warning(f"User {request.user.id} doesn't have permission to update {file.name}")
                        continue
                    
                    # Get the next version number
                    latest_version = existing_document.versions.order_by('-version_number').first()
                    next_version_number = (latest_version.version_number + 1) if latest_version else 1
                    
                    # Create new version
                    version = DocumentVersion.objects.create(
                        document=existing_document,
                        uploaded_by=request.user,
                        document_path=s3_url,
                        change_description=request.POST.get('description', 'New version'),
                        version_number=next_version_number,
                        archived=False
                    )
                    
                    # Update document with latest version and unarchive if it was archived
                    existing_document.latest_version = version
                    existing_document.size = file.size  # Update file size
                    if existing_document.archived:
                        existing_document.archived = False
                    existing_document.updated_at = timezone.now()
                    existing_document.save()
                    
                    # Link to transaction - use the new version
                    version_to_use = get_document_latest_version_number(
                        existing_document, 
                        request.POST.get('version_override')
                    )
                    
                    # Check if document is already linked to this transaction
                    transaction_doc = TransactionDocument.objects.filter(
                        transaction=transaction,
                        document=existing_document
                    ).first()
                    
                    if transaction_doc:
                        # Update existing transaction document to use the new version
                        transaction_doc.version = version_to_use
                        transaction_doc.is_latest = True
                        transaction_doc.uploaded_by = request.user
                        transaction_doc.save()
                    else:
                        # Create new transaction document link
                        TransactionDocument.objects.create(
                            transaction=transaction,
                            document=existing_document,
                            uploaded_by=request.user,
                            version=version_to_use,
                            is_latest=True
                        )
                    
                    added_count += 1
                    uploaded_files.append({
                        'id': str(existing_document.id),
                        'name': existing_document.document_name,
                        'message': f'New version of {file.name} uploaded and added to transaction successfully'
                    })
                else:
                    # Calculate hierarchy values for the document
                    parent_depth = target_folder.hierarchy_depth if target_folder else 0
                    document_depth = parent_depth + 1
                    
                    # Build hierarchy path for the document
                    parent_hierarchy_path = target_folder.hierarchy_path if target_folder else ''
                    document_hierarchy_path = f"{parent_hierarchy_path}/{file.name}" if parent_hierarchy_path else file.name
                    
                    # Create new document record
                    document = Document.objects.create(
                        dataroom=dataroom,
                        document_name=file.name,
                        document_path=target_document_path,
                        document_type=document_type,
                        size=file.size,
                        owner=request.user,
                        parent=target_folder,
                        is_folder=False,
                        archived=False,
                        hierarchy_depth=document_depth,
                        hierarchy_path=document_hierarchy_path
                    )
                    
                    # Create initial version
                    version = DocumentVersion.objects.create(
                        document=document,
                        uploaded_by=request.user,
                        document_path=s3_url,
                        change_description='Initial upload',
                        version_number=1,
                        archived=False
                    )
                    
                    # Set the latest version
                    document.latest_version = version
                    document.save()
                    
                    # Link to transaction - for new uploads, always use the latest version (which is 1 for new documents)
                    version_to_use = get_document_latest_version_number(
                        document, 
                        request.POST.get('version_override')
                    )
                    TransactionDocument.objects.create(
                        transaction=transaction,
                        document=document,
                        uploaded_by=request.user,
                        version=version_to_use,
                        is_latest=True
                    )
                    
                    added_count += 1
                    uploaded_files.append({
                        'id': str(document.id),
                        'name': document.document_name,
                        'message': f'{file.name} uploaded and added to transaction successfully'
                    })
                    uploaded_files.append({
                        'id': str(document.id),
                        'name': document.document_name,
                        'message': f'{file.name} uploaded and added to transaction successfully'
                    })
            except Exception as e:
                logger.error(f"Error processing file {file.name}: {str(e)}", exc_info=True)
                failed_files.append({'name': file.name, 'error': f'Error processing file: {str(e)}'})
                continue

        # Prepare response data
        response_data = {
            'success': len(uploaded_files) > 0,
            'uploaded_count': len(uploaded_files),
            'failed_count': len(failed_files),
            'uploaded_files': uploaded_files,
            'failed_files': failed_files,
            'added_count': added_count
        }
        
        # Build detailed message with failed file names
        if len(uploaded_files) > 0 and len(failed_files) == 0:
            # All files uploaded successfully
            response_data['message'] = f'All {len(uploaded_files)} file{"s" if len(uploaded_files) > 1 else ""} uploaded and added to transaction successfully'
        elif len(uploaded_files) > 0 and len(failed_files) > 0:
            # Some files uploaded, some failed
            failed_names = [file['name'].strip() for file in failed_files]
            failed_names_html = '<br>'.join(failed_names[:5])
            if len(failed_files) > 5:
                failed_names_html += f'<br>... and {len(failed_files) - 5} more files'
            response_data['message'] = (
                f'{len(uploaded_files)} file{"s" if len(uploaded_files) > 1 else ""} uploaded and added to transaction successfully.<br><br>'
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
        
        if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
            if added_count > 0:
                messages.success(request, response_data['message'])
            else:
                messages.error(request, response_data['message'])
            
            return redirect('transaction-detail', pk=transaction.pk)
        
        # For AJAX requests, return detailed response
        if len(uploaded_files) == 0 and len(failed_files) > 0:
            return Response(response_data, status=status.HTTP_400_BAD_REQUEST)
        
        return Response(response_data)

    @action(detail=True, methods=['post'], url_path='remove-document/(?P<doc_id>[^/.]+)')
    def remove_document(self, request, pk=None, doc_id=None):
        """Remove a document from the transaction (soft delete)"""
        transaction = self.get_object()
        current_folder = request.GET.get('folder', '')
        
        # Check if user can manage transaction documents (owners, admins, editors)
        if not (transaction.owner == request.user or can_manage_transaction_documents(request.user, transaction.startup)):
            if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, 'You do not have permission to remove documents from this transaction.')
                return redirect('transaction-detail', pk=transaction.pk)
            return Response({'error': 'Permission denied'}, status=status.HTTP_403_FORBIDDEN)
        
        # Check if transaction is completed
        if transaction.status == 'COMPLETED':
            if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, 'Cannot remove documents from completed transactions.')
                redirect_url = reverse('transaction-detail', kwargs={'pk': transaction.pk})
                if current_folder:
                    redirect_url = f"{redirect_url}?folder={current_folder}"
                return redirect(redirect_url)
            return Response({'error': 'Cannot remove documents from completed transactions'}, status=status.HTTP_403_FORBIDDEN)
        
        try:
            transaction_document = TransactionDocument.objects.get(
                document_id=doc_id,
                transaction=transaction
            )
            transaction_document.delete()
            
            if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.success(request, 'Document removed from transaction successfully.')
                redirect_url = reverse('transaction-detail', kwargs={'pk': transaction.pk})
                if current_folder:
                    redirect_url = f"{redirect_url}?folder={current_folder}"
                return redirect(redirect_url)
            
            return Response({'message': 'Document removed from transaction'}, status=status.HTTP_200_OK)
            
        except TransactionDocument.DoesNotExist:
            if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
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
        
        try:
            # Ensure document_id is a valid UUID
            try:
                # If it's a string, try to convert it to UUID
                if isinstance(document_id, str):
                    import uuid
                    document_id = uuid.UUID(document_id)
                # If it's already a UUID object, use it as is
            except (ValueError, TypeError, AttributeError) as e:
                logger.error(f"Invalid document_id format: {document_id}, Error: {str(e)}")
                messages.error(request, 'Invalid document ID format.')
                return redirect('transaction-detail', pk=pk)
            
            transaction = self.get_object()
            
            # Check if user has access to the transaction
            has_access = False
            
            # User is transaction owner
            if transaction.owner == request.user:
                has_access = True
            
            # User has transaction access through business profile
            if not has_access:
                user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
                
                if user_business_profile and user_business_profile.business_profile:
                    access_exists = TransactionAccess.objects.filter(
                        transaction=transaction,
                        investor=user_business_profile.business_profile,
                        can_view=True,
                        invitation_accepted=True
                    ).exists()
                    
                    if access_exists:
                        has_access = True
            
            if not has_access:
                logger.warning(f"Access denied for user {request.user.id} to transaction {transaction.id}")
                messages.error(request, 'You do not have permission to view documents in this transaction.')
                return redirect('transaction-detail', pk=transaction.pk)
            
            # Check if document exists in transaction
            try:
                transaction_document = TransactionDocument.objects.get(
                    transaction=transaction,
                    document_id=document_id
                )
            except TransactionDocument.DoesNotExist:
                logger.error(f"Document {document_id} not found in transaction {transaction.id}")
                messages.error(request, 'Document not found in this transaction.')
                return redirect('transaction-detail', pk=transaction.pk)
            except Exception as e:
                logger.error(f"Error finding transaction document: {str(e)}")
                messages.error(request, f'Error finding document in transaction: {str(e)}')
                return redirect('transaction-detail', pk=transaction.pk)
            
            # Redirect to the document preview view with specific version in URL
            try:
                # First, set the transaction_document attribute on the request (as backup)
                request.transaction_document = transaction_document
                
                # Create a URL with the specific version parameter
                from django.urls import reverse
                preview_url = reverse('document_preview', kwargs={'document_id': document_id})
                preview_url = f"{preview_url}?version={transaction_document.version}&from_transaction={transaction.id}"
                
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
        Supports search by name, company name, and email.
        If an email matches multiple business profiles, returns all with their roles.
        
        Returns results even if the business profile already has access to the transaction.
        Results include a 'has_access' flag to indicate if the profile is already part of the transaction.
        """
        from ..models import UserBusinessProfile, CustomUser
        
        query = request.GET.get('q', '')
        if not query:
            return Response([])

        transaction = self.get_object()
        
        # Check if query looks like an email
        is_email_search = '@' in query
        
        # Build search query
        search_query = Q()
        
        if is_email_search:
            # Email search: find all business profiles associated with this email
            # Search by owner email or through UserBusinessProfile
            search_query = (
                Q(owner__email__icontains=query) |
                Q(user_profiles__user__email__icontains=query)
            )
        else:
            # Name and company search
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
                    Q(owner__last_name__icontains=name_part) |
                    Q(user_profiles__user__first_name__icontains=name_part) |
                    Q(user_profiles__user__last_name__icontains=name_part)
                )
            
            # Add company name search
            name_query |= Q(company_name__icontains=query)
            search_query = name_query
        
        # Get all matching business profiles (both investor and startup types)
        # Prefetch transaction_access to check if profile already has access
        investors = BusinessProfile.objects.select_related('owner').prefetch_related(
            'user_profiles__user',
            'transaction_access'
        ).filter(
            search_query
        ).distinct()
        
        # Build a set of business profile IDs that already have access to this transaction
        # This is more efficient than checking in the loop
        # Convert to strings for consistent comparison
        existing_access_profile_ids = set(
            str(profile_id) for profile_id in TransactionAccess.objects.filter(
                transaction=transaction,
                investor__isnull=False
            ).values_list('investor_id', flat=True)
        )
        
        # Build results with role information
        results = []
        seen_combinations = set()  # Track (business_profile_id, email) to avoid duplicates
        
        for investor in investors[:10]:  # Limit to 10 results to allow for multiple profiles per email
            # Check if this business profile already has access to the transaction
            has_access = str(investor.id) in existing_access_profile_ids
            
            # Get owner information
            owner_email = investor.owner.email
            owner_name = investor.owner.get_full_name()
            
            # Block only if THIS business profile is a Startup type
            # Don't block Investor profiles even if the user also has Startup profiles
            is_startup_profile = investor.user_profile_type == BusinessProfile.UserProfileType.STARTUP
            
            # Check if owner matches the search query
            owner_matches = False
            if is_email_search:
                owner_matches = query.lower() in owner_email.lower()
            else:
                owner_matches = True  # For name/company search, owner is always relevant
            
            if owner_matches:
                key = (str(investor.id), owner_email.lower())
                if key not in seen_combinations:
                    seen_combinations.add(key)
                    results.append({
                        'id': str(investor.id),
                        'company_name': investor.company_name,
                        'owner_name': owner_name,
                        'email': owner_email,
                        'role': 'Owner',
                        'is_existing': True,
                        'profile_type': investor.user_profile_type,
                        'user_id': str(investor.owner.id),  # Include owner user ID
                        'is_owner': True,  # Flag to indicate this is the owner
                        'is_startup_user': is_startup_profile,  # Block only if THIS profile is Startup type
                        'has_access': has_access  # Flag to indicate if this profile already has access to the transaction
                    })
            
            # Check for users associated through UserBusinessProfile
            for user_profile in investor.user_profiles.all():
                user = user_profile.user
                user_email = user.email
                
                # Check if this user matches the search query
                user_matches = False
                if is_email_search:
                    user_matches = query.lower() in user_email.lower()
                else:
                    # For name search, check if user's name matches
                    user_matches = any(
                        name_part.lower() in user.first_name.lower() or 
                        name_part.lower() in user.last_name.lower()
                        for name_part in query.split()
                    )
                
                if user_matches:
                    key = (str(investor.id), user_email.lower())
                    if key not in seen_combinations:
                        seen_combinations.add(key)
                        # Block only if THIS business profile is a Startup type
                        # Don't block Investor profiles even if the user also has Startup profiles
                        is_startup_profile = investor.user_profile_type == BusinessProfile.UserProfileType.STARTUP
                        
                        # Get role display name
                        role_display = dict(UserBusinessProfile.UserRole.choices).get(
                            user_profile.role, 
                            user_profile.role.capitalize()
                        )
                        results.append({
                            'id': str(investor.id),
                            'company_name': investor.company_name,
                            'owner_name': user.get_full_name() or user.email,
                            'email': user_email,
                            'role': role_display,
                            'is_existing': True,
                            'profile_type': investor.user_profile_type,
                            'user_id': str(user.id),  # Include user ID for non-owner invitations
                            'is_owner': False,  # Flag to indicate this is not the owner
                            'is_startup_user': is_startup_profile,  # Block only if THIS profile is Startup type
                            'has_access': has_access  # Flag to indicate if this profile already has access to the transaction
                        })
        
        # Sort results: prioritize exact email matches, then by relevance
        if is_email_search:
            query_lower = query.lower()
            results.sort(key=lambda x: (
                0 if query_lower in x['email'].lower() else 1,
                x['email'].lower()
            ))
        else:
            # Sort by company name for name/company searches
            results.sort(key=lambda x: x['company_name'])
        
        # Limit final results to 10
        return Response(results[:10])

    @action(detail=True, methods=['post'])
    def invite_investors(self, request, pk=None):
        """
        Invite investors to join a transaction.
        
        IMPORTANT: Access is COMPANY-WIDE based on BusinessProfile.
        When you invite a user from a BusinessProfile, ALL users in that 
        BusinessProfile (owner, admins, editors, viewers) will have access 
        to the transaction. The invitation email is sent to the specific 
        user, but access is shared across the entire BusinessProfile.
        """
        transaction = self.get_object()
        
        # Check if user has permission to invite investors (owners, admins, editors only - not viewers)
        if not can_modify_transaction_attributes(request.user, transaction.startup):
            return Response({
                'error': 'You do not have permission to invite investors to this transaction.',
                'message': 'Only owners, admins, and editors can invite investors to transactions.'
            }, status=status.HTTP_403_FORBIDDEN)
        
        # Check if startup owner has completed KYC
        # if not transaction.startup.owner.has_completed_kyc:
        #     return Response({
        #         'error': 'KYC verification must be completed before inviting investors.',
        #         'message': 'You need to complete KYC/AML verification before inviting investors to this transaction.'
        #     }, status=400)
        
        # Check if transaction is completed
        if transaction.status == 'COMPLETED':
            return Response({
                'error': 'Cannot invite investors to completed transactions.',
                'message': 'This transaction has been completed and no new investors can be invited.'
            }, status=400)
        
        investor_ids = request.data.get('investor_ids', [])
        user_invitations = request.data.get('user_invitations', [])  # List of {investor_id, user_id, user_email}
        emails = request.data.get('emails', [])  # List of email addresses for new user invitations
        # View documents and Request versions are always required and enabled
        can_view = True  # Always True - cannot be disabled
        can_download = request.data.get('can_download', False)
        can_edit = True  # Always True - cannot be disabled

        if (not investor_ids or not isinstance(investor_ids, list) or len(investor_ids) == 0) and \
           (not user_invitations or not isinstance(user_invitations, list) or len(user_invitations) == 0) and \
           (not emails or not isinstance(emails, list) or len(emails) == 0):
            return Response({
                'error': 'At least one investor ID, user invitation, or email address is required'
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
            # Note: register_url is None for existing users (they already have accounts)
            context = {
                'transaction_name': str(transaction),
                'shared_by': request.user.get_full_name() or request.user.email,
                'company_name': transaction.startup.company_name,
                'can_view': can_view,
                'can_download': can_download,
                'can_edit': can_edit,
                'invitation_token': invitation_token,
                'register_url': None,  # Existing users don't need signup link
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
{' -  Request new versions' if can_edit else ''}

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

        # Process user-specific invitations (editors/viewers/admins who are not owners)
        from ..models import CustomUser
        from ..models import UserBusinessProfile
        for user_invitation in user_invitations:
            investor_id = user_invitation.get('investor_id')
            user_id = user_invitation.get('user_id')
            user_email = user_invitation.get('user_email')
            
            if not investor_id or not user_id or not user_email:
                failed_invitations.append({
                    'investor_id': investor_id,
                    'user_id': user_id,
                    'reason': 'Missing required fields (investor_id, user_id, or user_email)'
                })
                continue
            
            try:
                # Verify the investor business profile exists and is an investor type
                investor = BusinessProfile.objects.get(
                    id=investor_id,
                    user_profile_type=BusinessProfile.UserProfileType.INVESTOR
                )
                
                # Verify the user exists and is associated with this business profile
                try:
                    user = CustomUser.objects.get(id=user_id, email=user_email)
                except CustomUser.DoesNotExist:
                    failed_invitations.append({
                        'investor_id': investor_id,
                        'user_id': user_id,
                        'user_email': user_email,
                        'reason': 'User not found'
                    })
                    continue
                
                # Safety check: Block if somehow a Startup profile got through
                # (This shouldn't happen due to the filter above, but adding as safety)
                if investor.user_profile_type == BusinessProfile.UserProfileType.STARTUP:
                    failed_invitations.append({
                        'investor_id': investor_id,
                        'user_id': user_id,
                        'user_email': user_email,
                        'reason': 'This email is already linked to a startup account. You cannot invite this user as an investor in the transaction. Please contact support to resolve this issue.'
                    })
                    continue
                
                # Verify user is associated with this business profile
                user_profile = UserBusinessProfile.objects.filter(
                    user=user,
                    business_profile=investor
                ).first()
                
                if not user_profile:
                    failed_invitations.append({
                        'investor_id': investor_id,
                        'user_id': user_id,
                        'user_email': user_email,
                        'reason': 'User is not associated with this business profile'
                    })
                    continue
                
                # Check if invitation already exists for this BusinessProfile
                # Access is company-wide, so we check by BusinessProfile, not email
                existing_access = TransactionAccess.objects.filter(
                    transaction=transaction,
                    investor=investor
                ).first()
                
                if existing_access:
                    # Access already exists for this BusinessProfile (company-wide access)
                    # All users in this BusinessProfile already have access
                    # Just update permissions and send notification email to this user
                    existing_access.can_view = can_view
                    existing_access.can_download = can_download
                    existing_access.can_edit = can_edit
                    existing_access.save()
                    
                    # Send notification email to the specific user
                    # (Access is company-wide, but we notify this user)
                    context = {
                        'transaction_name': str(transaction),
                        'shared_by': request.user.get_full_name() or request.user.email,
                        'company_name': transaction.startup.company_name,
                        'can_view': can_view,
                        'can_download': can_download,
                        'can_edit': can_edit,
                        'invitation_token': existing_access.invitation_token or str(uuid.uuid4()),
                        'register_url': None,  # Existing users don't need signup link
                        'year': datetime.now().year,
                        **get_theme_context()
                    }
                    
                    html_message = render_to_string('emails/transaction_access_notification.html', context)
                    plain_message = f"""
Access granted to transaction: {transaction}

{context['shared_by']} has granted you access to a transaction for {context['company_name']}.

Access Permissions:
{' - View transaction details' if can_view else ''}
{' - Download transaction documents' if can_download else ''}
{' - Request new versions' if can_edit else ''}

You can access this transaction from your dashboard.

Best regards,
The Waafir Team
                    """
                    
                    try:
                        send_mail(
                            subject=f'Access granted to transaction: {transaction}',
                            message=plain_message,
                            from_email=settings.DEFAULT_FROM_EMAIL,
                            recipient_list=[user_email],
                            html_message=html_message,
                            fail_silently=False
                        )
                        
                        successful_invitations.append({
                            'investor_id': investor_id,
                            'user_id': user_id,
                            'access_id': str(existing_access.id),
                            'email': user_email,
                            'company_name': investor.company_name,
                            'user_name': user.get_full_name() or user_email,
                            'role': user_profile.role,
                            'can_view': can_view,
                            'can_download': can_download,
                            'can_edit': can_edit,
                            'updated': True,
                            'note': 'Access already existed for this BusinessProfile (company-wide)'
                        })
                    except Exception as e:
                        logger.error(f"Failed to send notification email to {user_email}: {str(e)}")
                        failed_invitations.append({
                            'investor_id': investor_id,
                            'user_id': user_id,
                            'user_email': user_email,
                            'reason': 'Failed to send notification email'
                        })
                    continue
                
                # Generate invitation token
                invitation_token = str(uuid.uuid4())
                
                # Create new access permission
                # NOTE: Access is company-wide - all users in this BusinessProfile will have access
                # We're just sending the invitation email to this specific user
                access = TransactionAccess.objects.create(
                    transaction=transaction,
                    investor=investor,  # Link to the business profile (company-wide access)
                    granted_by=request.user,
                    can_view=can_view,
                    can_download=can_download,
                    can_edit=can_edit,
                    invitation_token=invitation_token,
                    email=user_email.lower(),  # Email for invitation notification (access is company-wide)
                    invitation_accepted=False
                )
                
                # Send notification email to the specific user
                # Note: register_url is None for existing users (they already have accounts)
                context = {
                    'transaction_name': str(transaction),
                    'shared_by': request.user.get_full_name() or request.user.email,
                    'company_name': transaction.startup.company_name,
                    'can_view': can_view,
                    'can_download': can_download,
                    'can_edit': can_edit,
                    'invitation_token': invitation_token,
                    'register_url': None,  # Existing users don't need signup link
                    'year': datetime.now().year,
                    **get_theme_context()
                }
                
                html_message = render_to_string('emails/transaction_access_notification.html', context)
                plain_message = f"""
Access granted to transaction: {transaction}

{context['shared_by']} has granted you access to a transaction for {context['company_name']}.

Access Permissions:
{' - View transaction details' if can_view else ''}
{' - Download transaction documents' if can_download else ''}
{' - Request new versions' if can_edit else ''}

You can access this transaction from your dashboard.

Best regards,
The Waafir Team
                """
                
                try:
                    send_mail(
                        subject=f'Access granted to transaction: {transaction}',
                        message=plain_message,
                        from_email=settings.DEFAULT_FROM_EMAIL,
                        recipient_list=[user_email],
                        html_message=html_message,
                        fail_silently=False
                    )
                    
                    successful_invitations.append({
                        'investor_id': investor_id,
                        'user_id': user_id,
                        'access_id': str(access.id),
                        'email': user_email,
                        'company_name': investor.company_name,
                        'user_name': user.get_full_name() or user_email,
                        'role': user_profile.role,
                        'can_view': can_view,
                        'can_download': can_download,
                        'can_edit': can_edit,
                        'updated': False
                    })
                except Exception as e:
                    logger.error(f"Failed to send invitation email to {user_email}: {str(e)}")
                    access.delete()
                    failed_invitations.append({
                        'investor_id': investor_id,
                        'user_id': user_id,
                        'user_email': user_email,
                        'reason': 'Failed to send invitation email'
                    })
                    
            except BusinessProfile.DoesNotExist:
                failed_invitations.append({
                    'investor_id': investor_id,
                    'user_id': user_id,
                    'user_email': user_email,
                    'reason': 'Invalid investor ID'
                })
                continue
            except Exception as e:
                logger.error(f"Error processing user invitation: {str(e)}")
                failed_invitations.append({
                    'investor_id': investor_id,
                    'user_id': user_id,
                    'user_email': user_email,
                    'reason': f'Error: {str(e)}'
                })
                continue

        # Process email-only invitations (for new users who don't have accounts yet)
        for email in emails:
            if not email or not isinstance(email, str):
                failed_invitations.append({
                    'email': email,
                    'reason': 'Invalid email address'
                })
                continue
            
            email = email.lower().strip()
            
            # Validate email format
            from django.core.validators import validate_email
            from django.core.exceptions import ValidationError
            try:
                validate_email(email)
            except ValidationError:
                failed_invitations.append({
                    'email': email,
                    'reason': 'Invalid email format'
                })
                continue
            
            # Check if user with this email already exists
            user_exists = False
            try:
                existing_user = CustomUser.objects.get(email=email)
                user_exists = True
                # Check if user is associated with any Startup business profile
                user_has_startup_profile = UserBusinessProfile.objects.filter(
                    user=existing_user,
                    business_profile__user_profile_type=BusinessProfile.UserProfileType.STARTUP,
                    role__in=[UserBusinessProfile.UserRole.OWNER, UserBusinessProfile.UserRole.EDITOR, UserBusinessProfile.UserRole.VIEWER]
                ).exists()
                
                if user_has_startup_profile:
                    failed_invitations.append({
                        'email': email,
                        'reason': 'This email is already linked to a startup account. You cannot invite this user as an investor in the transaction. Please contact support to resolve this issue.'
                    })
                    continue
            except CustomUser.DoesNotExist:
                # User doesn't exist yet - this is fine, they'll create an account when accepting
                user_exists = False
            
            # Check if invitation already exists for this email
            existing_access = TransactionAccess.objects.filter(
                transaction=transaction,
                email=email
            ).first()
            
            if existing_access:
                # Update existing access permissions
                existing_access.can_view = can_view
                existing_access.can_download = can_download
                existing_access.can_edit = can_edit
                existing_access.save()
                
                successful_invitations.append({
                    'email': email,
                    'access_id': str(existing_access.id),
                    'can_view': can_view,
                    'can_download': can_download,
                    'can_edit': can_edit,
                    'updated': True
                })
                continue
            
            # Generate invitation token
            invitation_token = str(uuid.uuid4())
            
            # Create new access permission for email-only invitation
            # Note: investor is None for email-only invitations until user creates account
            access = TransactionAccess.objects.create(
                transaction=transaction,
                investor=None,  # Will be set when user creates investor profile
                granted_by=request.user,
                can_view=can_view,
                can_download=can_download,
                can_edit=can_edit,
                invitation_token=invitation_token,
                email=email,
                invitation_accepted=False
            )
            
            # Generate register URL for new users only (email-only invitations)
            register_url = None
            if not user_exists:
                # Generate register URL with token and type=transaction for new users
                frontend_url = getattr(settings, 'FRONTEND_URL')
                register_url = f"{frontend_url}/register/?token={invitation_token}&type=transaction"
            
            # Send notification email
            context = {
                'transaction_name': str(transaction),
                'shared_by': request.user.get_full_name() or request.user.email,
                'company_name': transaction.startup.company_name,
                'can_view': can_view,
                'can_download': can_download,
                'can_edit': can_edit,
                'invitation_token': invitation_token,
                'register_url': register_url,  # Only set for new users (email-only invitations)
                'year': datetime.now().year,
                **get_theme_context()
            }
            
            html_message = render_to_string('emails/transaction_access_notification.html', context)
            plain_message = f"""
Access granted to transaction: {transaction}

{context['shared_by']} has granted you access to a transaction for {context['company_name']}.

Access Permissions:
{' - View transaction details' if can_view else ''}
{' - Download transaction documents' if can_download else ''}
{' - Request new versions' if can_edit else ''}

You can access this transaction from your dashboard.

Best regards,
The Waafir Team
            """
            
            try:
                send_mail(
                    subject=f'Access granted to transaction: {transaction}',
                    message=plain_message,
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[email],
                    html_message=html_message,
                    fail_silently=False
                )
                
                successful_invitations.append({
                    'email': email,
                    'access_id': str(access.id),
                    'can_view': can_view,
                    'can_download': can_download,
                    'can_edit': can_edit,
                    'updated': False
                })
            except Exception as e:
                logger.error(f"Failed to send invitation email to {email}: {str(e)}")
                access.delete()
                failed_invitations.append({
                    'email': email,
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

    @action(detail=True, methods=['post'], url_path='resend-invitation/(?P<access_id>[^/.]+)')
    def resend_invitation(self, request, pk=None, access_id=None):
        """Resend invitation email to a pending user"""
        try:
            # Validate access_id
            if not access_id or access_id == '0':
                return Response(
                    {'success': False, 'error': 'Invalid access ID'}, 
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            transaction = self.get_object()
            
            # Check if user has permission to resend invitations (owners, admins, editors only - not viewers)
            if not can_modify_transaction_attributes(request.user, transaction.startup):
                if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                    messages.error(request, 'You do not have permission to resend invitations. Only owners, admins, and editors can resend invitations.')
                    return redirect('transaction-detail', pk=transaction.pk)
                return Response({'success': False, 'error': 'You do not have permission to resend invitations. Only owners, admins, and editors can resend invitations.'}, status=status.HTTP_403_FORBIDDEN)
            
            access = transaction.access_permissions.get(id=access_id)

            # Actually send the invitation email
            email_sent = access.send_invitation_email(request.user)

            if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                if email_sent:
                    messages.success(request, 'Invitation has been resent successfully.')
                else:
                    messages.error(request, 'Failed to resend invitation. Please try again.')
                return redirect('transaction-detail', pk=transaction.pk)

            if email_sent:
                return Response({'success': True, 'message': 'Invitation resent successfully'})
            else:
                return Response({'success': False, 'error': 'Failed to resend invitation'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        except (Transaction.DoesNotExist, TransactionAccess.DoesNotExist) as e:
            if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, 'Unable to resend invitation. Please try again.')
                return redirect('transaction-detail', pk=transaction.pk)

            return Response(
                {'success': False, 'error': 'Transaction or access permission not found'}, 
                status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:
            return Response(
                {'success': False, 'error': str(e)}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    @action(detail=True, methods=['post'], url_path='revoke-access/(?P<access_id>[^/.]+)')
    def revoke_access(self, request, pk=None, access_id=None):
        """Revoke investor access to the transaction"""
        try:
            transaction = self.get_object()
            
            # Verify current user is allowed to revoke access (owners, admins, editors only - not viewers)
            if not can_modify_transaction_attributes(request.user, transaction.startup):
                if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                    messages.error(request, 'You do not have permission to revoke access. Only owners, admins, and editors can revoke investor access.')
                    return redirect('transaction-detail', pk=transaction.pk)
                return Response(
                    {'error': 'You do not have permission to revoke access. Only owners, admins, and editors can revoke investor access.'}, 
                    status=status.HTTP_403_FORBIDDEN
                )
            
            # Check if transaction is completed
            if transaction.status == 'COMPLETED':
                if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                    messages.error(request, 'Cannot revoke access from completed transactions.')
                    return redirect('transaction-detail', pk=transaction.pk)
                return Response(
                    {'error': 'Cannot revoke access from completed transactions'}, 
                    status=status.HTTP_403_FORBIDDEN
                )
                
            # Get the access permission
            access = transaction.access_permissions.get(id=access_id)
            
            # Store investor info for success message
            investor_email = access.email
            investor_name = access.investor.owner.get_full_name() if access.investor else "Invited user"
            
            # Delete the access permission
            access.delete()
            
            # Return appropriate response
            if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.success(
                    request, 
                    f'Access for {investor_name} ({investor_email}) has been revoked successfully.'
                )
                return redirect('transaction-detail', pk=transaction.pk)
            
            return Response({
                'message': f'Access for {investor_name} ({investor_email}) has been revoked successfully'
            })
            
        except Transaction.DoesNotExist:
            if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, 'Transaction not found.')
                return redirect('transaction-list')
            return Response(
                {'error': 'Transaction not found'}, 
                status=status.HTTP_404_NOT_FOUND
            )
        except TransactionAccess.DoesNotExist:
            if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, 'Access permission not found.')
                return redirect('transaction-detail', pk=transaction.pk)
            return Response(
                {'error': 'Access permission not found'}, 
                status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:
            logger.exception(f"Error revoking access: {str(e)}")
            if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, f'An error occurred: {str(e)}')
                return redirect('transaction-detail', pk=transaction.pk)
            return Response(
                {'error': f'An error occurred: {str(e)}'}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @action(detail=True, methods=['get'], url_path='investors')
    def get_investors(self, request, pk=None):
        """Get list of investors (accepted and pending) for AJAX pagination"""
        try:
            transaction = self.get_object()
            
            # Get pagination parameters
            page = int(request.GET.get('page', 1))
            per_page = int(request.GET.get('per_page', 10))
            search_query = request.GET.get('search', '').strip()
            
            # Get all access permissions for this transaction
            access_queryset = transaction.access_permissions.all().select_related(
                'investor', 'investor__owner', 'granted_by'
            ).order_by('-created_at')
            
            # Apply search filter if provided
            if search_query:
                from django.db.models import Q
                access_queryset = access_queryset.filter(
                    Q(email__icontains=search_query) |
                    Q(investor__company_name__icontains=search_query) |
                    Q(investor__owner__first_name__icontains=search_query) |
                    Q(investor__owner__last_name__icontains=search_query)
                )
            
            # Paginate
            from django.core.paginator import Paginator
            paginator = Paginator(access_queryset, per_page)
            page_obj = paginator.get_page(page)
            
            # Format the investor data
            investors_data = []
            for access in page_obj:
                investor_data = {
                    'access_id': access.id,
                    'investor_id': access.investor.id if access.investor else None,
                    'status': 'accepted' if access.invitation_accepted else 'pending',
                    'email': access.email,
                    'name': '',
                    'company_name': '',
                    'profile_picture': None,
                    'invited_by': access.granted_by.get_full_name() if access.granted_by else '',
                    'created_at': access.created_at.isoformat() if access.created_at else '',
                    'commitment_amount': None,
                    'can_download': access.can_download,
                    'can_edit': access.can_edit,
                    'can_revoke': transaction.owner == request.user
                }
                
                # Get investor details based on status
                if access.invitation_accepted and access.investor and access.investor.owner:
                    # Accepted investor
                    investor_data['name'] = access.investor.owner.get_full_name()
                    investor_data['company_name'] = access.investor.company_name
                    if access.investor.owner.profile_picture:
                        investor_data['profile_picture'] = access.investor.owner.profile_picture.url
                    
                    # Get commitment amount if available
                    from ..models import InvestorCommitment
                    commitment = InvestorCommitment.objects.filter(
                        transaction=transaction,
                        investor=access.investor
                    ).first()
                    if commitment:
                        investor_data['commitment_amount'] = float(commitment.amount)
                else:
                    # Pending invitation
                    investor_data['name'] = access.investor.company_name if access.investor else 'Pending Registration'
                    investor_data['company_name'] = access.investor.company_name if access.investor else 'Pending Registration'
                
                investors_data.append(investor_data)
            
            # Build pagination info
            pagination_info = {
                'current_page': page_obj.number,
                'total_pages': paginator.num_pages,
                'has_previous': page_obj.has_previous(),
                'has_next': page_obj.has_next(),
                'previous_page_number': page_obj.previous_page_number() if page_obj.has_previous() else None,
                'next_page_number': page_obj.next_page_number() if page_obj.has_next() else None,
                'start_index': page_obj.start_index(),
                'end_index': page_obj.end_index(),
                'total_items': paginator.count,
                'page_range': list(paginator.page_range)
            }
            
            return Response({
                'investors': investors_data,
                'pagination': pagination_info
            })
            
        except Exception as e:
            logger.exception(f"Error getting investors: {str(e)}")
            return Response(
                {'error': str(e)}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


    @action(detail=True, methods=['get'], url_path='document-versions/(?P<doc_id>[^/.]+)')
    def get_document_versions(self, request, pk=None, doc_id=None):
        """Get available versions for a document in this transaction"""
        transaction = self.get_object()
        
        # Check if user can manage transaction documents (owners, admins, editors)
        if not (transaction.owner == request.user or can_manage_transaction_documents(request.user, transaction.startup)):
            return Response({'error': 'Permission denied'}, status=status.HTTP_403_FORBIDDEN)
        
        try:
            # Get the transaction document
            transaction_document = TransactionDocument.objects.select_related('document').get(
                transaction=transaction,
                document_id=doc_id
            )
            document = transaction_document.document
            
            # Get all versions of this document
            versions = document.versions.order_by('-version_number')
            
            versions_data = [{
                'version_number': version.version_number,
                'uploaded_by': f"{version.uploaded_by.first_name} {version.uploaded_by.last_name}",
                'upload_timestamp': version.upload_timestamp.isoformat(),
                'description': version.change_description or '',
                'is_current_in_transaction': version.version_number == transaction_document.version,
                'is_latest_document_version': version.version_number == (document.latest_version.version_number if document.latest_version else 0),
                'archived': version.archived
            } for version in versions]
            
            return Response({
                'document_name': document.document_name,
                'current_version_in_transaction': transaction_document.version,
                'versions': versions_data
            })
            
        except TransactionDocument.DoesNotExist:
            return Response({'error': 'Document not found in this transaction'}, status=status.HTTP_404_NOT_FOUND)

    @action(detail=True, methods=['post'], url_path='switch-document-version/(?P<doc_id>[^/.]+)')
    def switch_document_version(self, request, pk=None, doc_id=None):
        """Switch the version of a document in this transaction"""
        transaction = self.get_object()
        
        # Check if user can manage transaction documents (owners, admins, editors)
        if not (transaction.owner == request.user or can_manage_transaction_documents(request.user, transaction.startup)):
            if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, 'You do not have permission to change document versions in this transaction.')
                return redirect('transaction-detail', pk=transaction.pk)
            return Response({'error': 'Permission denied'}, status=status.HTTP_403_FORBIDDEN)
        
        # Check if transaction is completed
        if transaction.status == 'COMPLETED':
            if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, 'Cannot change document versions in completed transactions.')
                return redirect('transaction-detail', pk=transaction.pk)
            return Response({'error': 'Cannot change document versions in completed transactions'}, status=status.HTTP_403_FORBIDDEN)
        
        new_version_number = request.POST.get('version_number')
        if not new_version_number:
            if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, 'Version number is required.')
                return redirect('transaction-detail', pk=transaction.pk)
            return Response({'error': 'Version number is required'}, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            new_version_number = int(new_version_number)
        except (ValueError, TypeError):
            if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, 'Invalid version number.')
                return redirect('transaction-detail', pk=transaction.pk)
            return Response({'error': 'Invalid version number'}, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            # Get the transaction document
            transaction_document = TransactionDocument.objects.select_related('document').get(
                transaction=transaction,
                document_id=doc_id
            )
            document = transaction_document.document
            
            # Validate that the requested version exists
            if not document.versions.filter(version_number=new_version_number).exists():
                if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                    messages.error(request, f'Version {new_version_number} does not exist for this document.')
                    return redirect('transaction-detail', pk=transaction.pk)
                return Response({'error': f'Version {new_version_number} does not exist for this document'}, status=status.HTTP_400_BAD_REQUEST)
            
            # Don't update if it's already the current version
            if transaction_document.version == new_version_number:
                if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                    messages.info(request, f'Document is already at version {new_version_number}.')
                    return redirect('transaction-detail', pk=transaction.pk)
                return Response({'message': f'Document is already at version {new_version_number}'})
            
            # Update the transaction document version using the model helper method
            old_version = transaction_document.version
            if not transaction_document.update_version(new_version_number):
                # This shouldn't happen since we already validated, but just in case
                if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                    messages.error(request, f'Failed to update to version {new_version_number}.')
                    return redirect('transaction-detail', pk=transaction.pk)
                return Response({'error': f'Failed to update to version {new_version_number}'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            
            if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.success(request, f'Successfully switched {document.document_name} from version {old_version} to version {new_version_number}.')
                return redirect('transaction-detail', pk=transaction.pk)
            
            return Response({
                'message': f'Successfully switched {document.document_name} from version {old_version} to version {new_version_number}',
                'old_version': old_version,
                'new_version': new_version_number,
                'is_latest': transaction_document.is_latest,
                'is_using_document_latest_version': transaction_document.is_using_latest_document_version
            })
            
        except TransactionDocument.DoesNotExist:
            if hasattr(request, 'accepted_renderer') and isinstance(request.accepted_renderer, TemplateHTMLRenderer):
                messages.error(request, 'Document not found in this transaction.')
                return redirect('transaction-detail', pk=transaction.pk)
            return Response({'error': 'Document not found in this transaction'}, status=status.HTTP_404_NOT_FOUND)

    # NEW PERMISSION MANAGEMENT ENDPOINTS
    @action(detail=True, methods=['get'], url_path='permissions/investors')
    def get_investor_permissions(self, request, pk=None):
        """Get all investors with their permission status and custom labels"""
        transaction = self.get_object()
        # Check permission (only transaction owner and admins)
        if not (transaction.owner == request.user or can_manage_transaction_documents(request.user, transaction.startup)):
            return Response({'error': 'Permission denied'}, status=status.HTTP_403_FORBIDDEN)
        
        try:
            investors_data = []
            for access in transaction.access_permissions.filter(invitation_accepted=True):
                try:
                    # Check if investor exists and has required attributes
                    if not access.investor:
                        logger.warning(f"TransactionAccess {access.id} has no investor")
                        continue
                    
                    if not access.investor.owner:
                        logger.warning(f"Investor {access.investor.id} has no owner")
                        continue
                    
                    # Safely check for custom permissions
                    has_custom_permissions = False
                    try:
                        has_custom_permissions = access.has_custom_document_permissions()
                    except Exception as perm_error:
                        logger.warning(f"Error checking custom permissions for access {access.id}: {str(perm_error)}")
                        has_custom_permissions = False
                    
                    investors_data.append({
                        'id': access.id,
                        'investor_id': access.investor.id,
                        'company_name': access.investor.company_name or 'Unknown Company',
                        'owner_name': access.investor.owner.get_full_name() or 'Unknown User',
                        'email': access.investor.owner.email or 'No Email',
                        'has_custom_permissions': has_custom_permissions,
                        'transaction_permissions': {
                            'can_view': True,  # Always true
                            'can_download': access.can_download,
                            'can_edit': access.can_edit
                        }
                    })
                except Exception as access_error:
                    logger.warning(f"Error processing access {access.id}: {str(access_error)}")
                    continue
            
            return Response({
                'success': True,
                'investors': investors_data,
                'total_count': len(investors_data)
            })
            
        except Exception as e:
            logger.exception(f"Error     getting investor permissions: {str(e)}")
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=['post'], url_path='permissions/set')
    def set_permissions(self, request, pk=None):
        """Set permissions for investor at transaction/folder/file level"""
        transaction = self.get_object()
        
        # Check permission (only transaction owner and admins)
        if not (transaction.owner == request.user or can_manage_transaction_documents(request.user, transaction.startup)):
            return Response({'error': 'Permission denied'}, status=status.HTTP_403_FORBIDDEN)
        
        # Check if transaction is completed
        if transaction.status == 'COMPLETED':
            return Response({'error': 'Cannot modify permissions for completed transactions'}, status=status.HTTP_403_FORBIDDEN)
        
        try:
            investor_access_id = request.data.get('investor_access_id')
            document_id = request.data.get('document_id')  # None for transaction level
            permissions = request.data.get('permissions', {})
            
            if not investor_access_id:
                return Response({'error': 'investor_access_id is required'}, status=status.HTTP_400_BAD_REQUEST)
            
            # Get transaction access
            try:
                access = TransactionAccess.objects.get(
                    id=investor_access_id,
                    transaction=transaction,
                    invitation_accepted=True
                )
            except TransactionAccess.DoesNotExist:
                return Response({'error': 'Investor access not found'}, status=status.HTTP_404_NOT_FOUND)
            
            if document_id is None:
                # Transaction-level permissions
                if 'can_download' in permissions:
                    access.can_download = permissions['can_download']
                if 'can_edit' in permissions:
                    access.can_edit = permissions['can_edit']
                access.save()
                
                # Clean up any custom document permissions that now match the new defaults
                cleaned_count = access.cleanup_redundant_custom_permissions()
                
                
                # Create LogEntry for transaction-level permission changes
                LogEntry.objects.create(
                    actor=request.user,
                    action=3,  # Update action
                    content_type=ContentType.objects.get_for_model(TransactionAccess),
                    object_id=str(access.id),
                    object_repr=f"""
                    Transaction-level permission updated for <strong>{access.investor.company_name}</strong><br>
                    Investor Name: <strong>{access.investor.owner.get_full_name()}</strong><br>
                    Download: <strong>{permissions.get('can_download', access.can_download)}</strong><br>
                    Can request new version: <strong>{permissions.get('can_edit', access.can_edit)}</strong>
                    """
                )
                
                # Send notification email
                self._send_permission_change_email(access, 'transaction', permissions)
                
                message = 'Transaction-level permissions updated successfully'
                if cleaned_count > 0:
                    message += f' and {cleaned_count} redundant custom permissions were removed'
                
                
                return Response({
                    'success': True,
                    'message': message,
                    'level': 'transaction',
                    'cleaned_custom_permissions': cleaned_count
                })
                
            else:
                # Document/folder-level permissions
                try:
                    document = Document.objects.get(
                        id=document_id, 
                        dataroom__business_profile=transaction.startup
                    )
                except Document.DoesNotExist:
                    return Response({'error': 'Document not found'}, status=status.HTTP_404_NOT_FOUND)
                
                # Validate document is in transaction
                if not TransactionDocument.objects.filter(
                    transaction=transaction,
                    document=document
                ).exists():
                    return Response({'error': 'Document not found in this transaction'}, status=status.HTTP_404_NOT_FOUND)
                
                
                # Handle folder vs document permissions differently
                if document.is_folder:
                    
                    # Import here for both branches to use
                    from core.models.transaction.transaction_investor_document_permission import TransactionInvestorDocumentPermission
                    
                    # For folders, use the cascading logic exclusively
                    if not permissions:
                        # Reset folder to inherit - remove any custom permissions
                        deleted_folder = TransactionInvestorDocumentPermission.objects.filter(
                            transaction=transaction,
                            investor_access=access,
                            document=document
                        ).delete()
                        
                        # Also remove any descendant custom permissions so they inherit from transaction
                        descendant_ids = document.get_descendant_ids()
                        if descendant_ids:
                            deleted_descendants = TransactionInvestorDocumentPermission.objects.filter(
                                transaction=transaction,
                                investor_access=access,
                                document_id__in=descendant_ids
                            ).delete()
                                                            
                        perm = None
                    else:
                        try:
                            # Apply folder permissions to entire hierarchy
                            access.apply_folder_permissions_to_hierarchy(document, permissions, request.user)
                            
                            # Query the result to verify it was saved
                            perm = TransactionInvestorDocumentPermission.objects.filter(
                                transaction=transaction,
                                investor_access=access,
                                document=document
                            ).first()
                            
                            if not perm:
                                logger.error(f"No permission record found after apply_folder_permissions_to_hierarchy")
                                
                        except Exception as e:
                            logger.error(f"Error in apply_folder_permissions_to_hierarchy: {str(e)}")
                            raise
                else:
                    # For regular documents, use the standard document permission logic
                    if not permissions:
                        # Remove any existing custom permissions for this document
                        from core.models.transaction.transaction_investor_document_permission import TransactionInvestorDocumentPermission
                        deleted_count = TransactionInvestorDocumentPermission.objects.filter(
                            transaction=transaction,
                            investor_access=access,
                            document=document
                        ).delete()[0]
                        
                        perm = None
                    else:
                        perm = access.set_document_permission(document, permissions, request.user)
                

                # Prepare permission display with default values when reverted
                download_permission = permissions.get('can_download')
                if download_permission is None:
                    download_display = f"Reverted to default transaction permission ({access.can_download})"
                else:
                    download_display = str(download_permission)
                
                edit_permission = permissions.get('can_edit')
                if edit_permission is None:
                    edit_display = f"Reverted to default transaction permission ({access.can_edit})"
                else:
                    edit_display = str(edit_permission)

                LogEntry.objects.create(
                    actor=request.user,
                    action=3,  # Access action
                    content_type=ContentType.objects.get_for_model(TransactionAccess),
                    object_id=str(access.id),
                    object_repr = f"""
                    Permission updated for <strong>{document.document_name}</strong><br>
                    Investor Company: <strong>{access.investor.company_name}</strong><br>
                    Investor Name: <strong>{access.investor.owner.get_full_name()}</strong><br>
                    Download: <strong>{download_display}</strong><br>
                    Can request new version: <strong>{edit_display}</strong>
                    """)
                    
                # Send notification email
                self._send_permission_change_email(access, document.document_name, permissions)
                
                return Response({
                    'success': True,
                    'message': f'Permissions updated for {document.document_name}',
                    'level': 'folder' if document.is_folder else 'document',
                    'document_name': document.document_name
                })
                
        except Exception as e:
            logger.exception(f"Error setting permissions: {str(e)}")
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=['get'], url_path='permissions/document/(?P<document_id>[^/.]+)')
    def get_document_permissions(self, request, pk=None, document_id=None):
        """
        Get all investor permissions for a specific document.
        
        IMPORTANT: This uses a hierarchical inheritance model for permissions where:
        1. Documents inherit permissions from their parent folders
        2. Child documents don't have their own database records unless explicitly overridden
        3. The get_effective_document_permissions() method traverses up the hierarchy
           to find applicable permissions from folders/ancestors
        
        This explains why direct database queries for child documents might show no records,
        even though permissions are correctly applied through inheritance.
        """
        transaction = self.get_object()
        
        # Check permission
        if not (transaction.owner == request.user or can_manage_transaction_documents(request.user, transaction.startup)):
            return Response({'error': 'Permission denied'}, status=status.HTTP_403_FORBIDDEN)
        
        try:
            document = Document.objects.get(
                id=document_id, 
                dataroom__business_profile=transaction.startup
            )
        except Document.DoesNotExist:
            return Response({'error': 'Document not found'}, status=status.HTTP_404_NOT_FOUND)
        
        # Validate document is in transaction
        if not TransactionDocument.objects.filter(
            transaction=transaction,
            document=document
        ).exists():
            return Response({'error': 'Document not found in this transaction'}, status=status.HTTP_404_NOT_FOUND)
        
        try:
            permissions_data = []
            for access in transaction.access_permissions.filter(invitation_accepted=True):
                # This uses inheritance - permissions don't need direct database records for each document
                effective_perms = access.get_effective_document_permissions(document)
                if effective_perms:  # Only include if document is accessible
                    permissions_data.append({
                        'investor_id': access.investor.id,
                        'investor_access_id': access.id,
                        'company_name': access.investor.company_name,
                        'owner_name': access.investor.owner.get_full_name(),
                        'email': access.investor.owner.email,
                        'permissions': effective_perms
                    })
            
            # Add information about inheritance to help debug permission issues
            parent_info = None
            if document.parent:
                parent_info = {
                    'id': str(document.parent.id),
                    'name': document.parent.document_name
                }
            
            return Response({
                'success': True,
                'document': {
                    'id': document.id,
                    'name': document.document_name,
                    'is_folder': document.is_folder,
                    'parent': parent_info
                },
                'investor_permissions': permissions_data,
                'total_count': len(permissions_data),
                'note': 'Permissions may be inherited from parent folders - database records not required for every document'
            })
            
        except Exception as e:
            logger.exception(f"Error getting document permissions: {str(e)}")
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=['get'], url_path='permissions/folder/(?P<folder_id>[^/.]+)/child-count')
    def get_folder_child_count(self, request, pk=None, folder_id=None):
        """
        Get the count of child documents in a folder for permission cascading display.
        """
        try:
            transaction = self.get_object()
            
            # Verify user access (only transaction owner and admins)
            if not (transaction.owner == request.user or can_manage_transaction_documents(request.user, transaction.startup)):
                return Response({'error': 'Access denied'}, status=status.HTTP_403_FORBIDDEN)
            
            # Get the folder document
            try:
                folder = Document.objects.get(
                    id=folder_id,
                    dataroom__business_profile=transaction.startup
                )
            except Document.DoesNotExist:
                return Response({'error': 'Folder not found'}, status=status.HTTP_404_NOT_FOUND)
            
            if not folder.is_folder:
                return Response({'error': 'Document is not a folder'}, status=status.HTTP_400_BAD_REQUEST)
            
            # Get child document IDs
            child_ids = folder.get_descendant_ids()
            
            # Filter to only include documents that are in this transaction
            from core.models.transaction.transaction_document import TransactionDocument
            transaction_doc_ids = TransactionDocument.objects.filter(
                transaction=transaction,
                document_id__in=child_ids
            ).values_list('document_id', flat=True)
            
            return Response({
                'success': True,
                'folder_id': str(folder.id),
                'folder_name': folder.document_name,
                'child_count': len(transaction_doc_ids),
                'total_descendants': len(child_ids)
            })
            
        except Exception as e:
            logger.exception(f"Error getting folder child count: {str(e)}")
            return Response({'error': 'Internal server error'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=['get'], url_path='commitments')
    def get_commitments(self, request, pk=None):
        """
        Get investor commitments for a transaction with pagination and search.
        """
        try:
            transaction = self.get_object()
            
            # Check if user has permission to view commitments
            if not (transaction.owner == request.user or can_manage_transaction_documents(request.user, transaction.startup)):
                return Response({'error': 'Permission denied'}, status=status.HTTP_403_FORBIDDEN)
            
            # Get search query
            search_query = request.GET.get('search', '').strip()
            
            # Get all commitments for this transaction
            from ..models import InvestorCommitment
            commitments = InvestorCommitment.objects.filter(
                transaction=transaction
            ).select_related('investor', 'investor__owner').order_by('-commitment_date', '-created_at')
            
            # Apply search filter if provided
            if search_query:
                commitments = commitments.filter(
                    Q(investor__owner__first_name__icontains=search_query) |
                    Q(investor__owner__last_name__icontains=search_query) |
                    Q(investor__owner__email__icontains=search_query) |
                    Q(investor__company_name__icontains=search_query) |
                    Q(notes__icontains=search_query)
                )
            
            # Paginate results
            page_number = request.GET.get('page', 1)
            paginator = Paginator(commitments, 10)  # 10 items per page
            
            try:
                page_obj = paginator.page(page_number)
            except PageNotAnInteger:
                page_obj = paginator.page(1)
            except EmptyPage:
                page_obj = paginator.page(paginator.num_pages)
            
            # Prepare commitment data
            commitments_data = []
            for commitment in page_obj:
                # Get profile picture URL
                profile_picture_url = None
                if commitment.investor.owner.profile_picture:
                    try:
                        profile_picture_url = commitment.investor.owner.profile_picture.url
                    except Exception:
                        profile_picture_url = None
                
                commitments_data.append({
                    'id': str(commitment.id),
                    'name': commitment.investor.owner.get_full_name(),
                    'email': commitment.investor.owner.email,
                    'profile_picture': profile_picture_url,
                    'amount': float(commitment.amount),
                    'currency': transaction.currency,
                    'date': commitment.commitment_date.isoformat() if commitment.commitment_date else None,
                    'description': commitment.notes or ''
                })
            
            # Prepare pagination data
            pagination_data = {
                'current_page': page_obj.number,
                'total_pages': paginator.num_pages,
                'has_previous': page_obj.has_previous(),
                'has_next': page_obj.has_next(),
                'previous_page_number': page_obj.previous_page_number() if page_obj.has_previous() else None,
                'next_page_number': page_obj.next_page_number() if page_obj.has_next() else None,
                'start_index': page_obj.start_index(),
                'end_index': page_obj.end_index(),
                'total_items': paginator.count,
                'page_range': list(paginator.page_range),
            }
            
            return Response({
                'success': True,
                'commitments': commitments_data,
                'pagination': pagination_data
            })
            
        except Exception as e:
            logger.exception(f"Error loading commitments: {str(e)}")
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=['get'], url_path='version-requests')
    def get_version_requests(self, request, pk=None):
        """
        Get document version requests for a transaction with pagination and search.
        """
        try:
            transaction = self.get_object()
            
            # Check if user has permission to view version requests
            if not (transaction.owner == request.user or can_manage_transaction_documents(request.user, transaction.startup)):
                return Response({'error': 'Permission denied'}, status=status.HTTP_403_FORBIDDEN)
            
            # Get search query
            search_query = request.GET.get('search', '').strip()
            
            # Get all version requests for this transaction
            from ..models.document_version_request import DocumentVersionRequest
            version_requests = DocumentVersionRequest.objects.filter(
                transaction=transaction
            ).select_related(
                'document', 
                'requested_by', 
                'approved_by', 
                'rejected_by'
            ).order_by('-created_at')
            
            # Apply search filter if provided
            if search_query:
                version_requests = version_requests.filter(
                    Q(document__document_name__icontains=search_query) |
                    Q(requested_by__first_name__icontains=search_query) |
                    Q(requested_by__last_name__icontains=search_query) |
                    Q(requested_by__email__icontains=search_query) |
                    Q(request_reason__icontains=search_query) |
                    Q(additional_notes__icontains=search_query)
                )
            
            # Paginate results
            page_number = request.GET.get('page', 1)
            paginator = Paginator(version_requests, 10)  # 10 items per page
            
            try:
                page_obj = paginator.page(page_number)
            except PageNotAnInteger:
                page_obj = paginator.page(1)
            except EmptyPage:
                page_obj = paginator.page(paginator.num_pages)
            
            # Prepare version request data
            version_requests_data = []
            for version_request in page_obj:
                # Get profile picture URL
                profile_picture_url = None
                if version_request.requested_by.profile_picture:
                    try:
                        profile_picture_url = version_request.requested_by.profile_picture.url
                    except Exception:
                        profile_picture_url = None
                
                version_requests_data.append({
                    'id': str(version_request.id),
                    'document_id': str(version_request.document.id),
                    'document_name': version_request.document.document_name,
                    'document_icon': version_request.document.icon_class,
                    'current_version': version_request.document.current_version,
                    'requester_name': version_request.requested_by.get_full_name(),
                    'requester_email': version_request.requested_by.email,
                    'profile_picture': profile_picture_url,
                    'created_at': version_request.created_at.isoformat(),
                    'status': version_request.status,
                    'status_display': version_request.get_status_display(),
                    'request_reason': version_request.request_reason,
                    'additional_notes': version_request.additional_notes or '',
                    'rejection_reason': version_request.rejection_reason or ''
                })
            
            # Prepare pagination data
            pagination_data = {
                'current_page': page_obj.number,
                'total_pages': paginator.num_pages,
                'has_previous': page_obj.has_previous(),
                'has_next': page_obj.has_next(),
                'previous_page_number': page_obj.previous_page_number() if page_obj.has_previous() else None,
                'next_page_number': page_obj.next_page_number() if page_obj.has_next() else None,
                'start_index': page_obj.start_index(),
                'end_index': page_obj.end_index(),
                'total_items': paginator.count,
                'page_range': list(paginator.page_range),
            }
            
            return Response({
                'success': True,
                'version_requests': version_requests_data,
                'pagination': pagination_data,
                'transaction_status': transaction.status,
                'is_completed': transaction.status == 'COMPLETED'
            })
            
        except Exception as e:
            logger.exception(f"Error loading version requests: {str(e)}")
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=['get'], url_path='permissions/folder')
    def get_folder_permissions(self, request, pk=None):
        """
        Get permissions for all files in the transaction, optimized for folder management.
        Returns permissions for all investors in the transaction.
        """
        try:
            transaction = self.get_object()
            
            # Verify user access (only transaction owner and admins)
            if not (transaction.owner == request.user or can_manage_transaction_documents(request.user, transaction.startup)):
                return Response({'error': 'Access denied'}, status=status.HTTP_403_FORBIDDEN)
            
            # Get the folder ID from query params (None = root level)
            folder_id = request.query_params.get('folder_id')
            
            # Get all transaction documents
            if folder_id:
                try:
                    folder = Document.objects.get(
                        id=folder_id,
                        dataroom__business_profile=transaction.startup
                    )
                    # Get all documents that have this folder in their hierarchy path
                    transaction_docs = TransactionDocument.objects.filter(
                        transaction=transaction,
                        document__hierarchy_path__contains=str(folder_id)
                    ).select_related('document')
                except Document.DoesNotExist:
                    return Response({'error': 'Folder not found'}, status=status.HTTP_404_NOT_FOUND)
            else:
                # Root level - get all transaction documents
                transaction_docs = TransactionDocument.objects.filter(
                    transaction=transaction
                ).select_related('document')
            
            # Organize by investor for the frontend
            permissions_by_investor = {}
            
            # Get all accepted investor accesses for this transaction
            investor_accesses = transaction.access_permissions.filter(invitation_accepted=True)
            
            for access in investor_accesses:
                investor_name = access.investor.company_name
                
                if investor_name not in permissions_by_investor:
                    permissions_by_investor[investor_name] = {
                        'investor_id': access.investor.id,
                        'access_id': access.id,
                        'documents': {}
                    }
                
                # Get permissions for each document for this investor
                for trans_doc in transaction_docs:
                    doc = trans_doc.document
                    doc_id = str(doc.id)
                    
                    # Get effective permissions for this document and investor
                    effective_perms = access.get_effective_document_permissions(doc)
                    
                    permissions_by_investor[investor_name]['documents'][doc_id] = {
                        'id': str(doc.id),
                        'name': doc.document_name,
                        'is_folder': doc.is_folder,
                        'hierarchy_depth': getattr(doc, 'hierarchy_depth', 0),
                        'permissions': {
                            str(access.id): {
                                'investor_company': investor_name,
                                'can_download': effective_perms.get('can_download', False),
                                'can_edit': effective_perms.get('can_edit', False),
                                'is_inherited': effective_perms.get('is_inherited', True),
                                'inherited_from_type': effective_perms.get('inherited_from_type', 'transaction'),
                                'inherited_from_name': effective_perms.get('inherited_from_name', 'Transaction Default')
                            }
                        }
                    }
            
            return Response({
                'success': True,
                'permissions_by_investor': permissions_by_investor,
                'folder_id': folder_id
            })
            
        except Exception as e:
            logger.exception(f"Error getting folder permissions: {str(e)}")
            return Response({'error': 'Internal server error'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=['post'], url_path='permissions/bulk-set')
    def set_bulk_permissions(self, request, pk=None):
        """Update permissions for multiple documents efficiently"""
        transaction = self.get_object()
        
        # Check permission
        if not (transaction.owner == request.user or can_manage_transaction_documents(request.user, transaction.startup)):
            return Response({'error': 'Permission denied'}, status=status.HTTP_403_FORBIDDEN)
        
        # Check if transaction is completed
        if transaction.status == 'COMPLETED':
            return Response({'error': 'Cannot modify permissions for completed transactions'}, status=status.HTTP_403_FORBIDDEN)
        
        try:
            investor_access_id = request.data.get('investor_access_id')
            document_ids = request.data.get('document_ids', [])
            permissions = request.data.get('permissions', {})
            
            if not investor_access_id or not document_ids or not permissions:
                return Response({
                    'error': 'investor_access_id, document_ids, and permissions are required'
                }, status=status.HTTP_400_BAD_REQUEST)
            
            # Get transaction access
            try:
                access = TransactionAccess.objects.get(
                    id=investor_access_id,
                    transaction=transaction,
                    invitation_accepted=True
                )
            except TransactionAccess.DoesNotExist:
                return Response({'error': 'Investor access not found'}, status=status.HTTP_404_NOT_FOUND)
            
            # Use bulk permission manager
            from core.utils.bulk_permission_manager import BulkPermissionManager
            permission_manager = BulkPermissionManager(transaction, access)
            
            result = permission_manager.set_bulk_permissions(document_ids, permissions, request.user)
            
            if result['success']:
                # Send notification email for bulk changes
                self._send_permission_change_email(
                    access, 
                    f"{result['processed']} documents", 
                    permissions
                )
                
                return Response({
                    'success': True,
                    'message': f"Bulk permissions updated for {result['processed']} documents",
                    'processed': result['processed'],
                    'errors': result['errors'],
                    'total': result['total']
                })
            else:
                return Response({
                    'success': False,
                    'error': result.get('error', 'Unknown error occurred')
                }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
                
        except Exception as e:
            logger.exception(f"Error setting bulk permissions: {str(e)}")
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def _send_permission_change_email(self, access, item_name, permissions):
        """Send email notification about permission changes"""
        try:
            from django.core.mail import send_mail
            from django.conf import settings
            from django.urls import reverse
            from django.template.loader import render_to_string
            from datetime import datetime
            
            # Build dashboard URL for the investor
            try:
                dashboard_url = self.request.build_absolute_uri(
                    reverse('investor-transaction-detail', kwargs={'pk': access.transaction.pk})
                )
            except:
                dashboard_url = None
            
            context = {
                'investor_name': access.investor.owner.get_full_name(),
                'company_name': access.investor.company_name,
                'transaction_name': str(access.transaction),
                'item_name': item_name,
                'permissions': permissions,
                'startup_name': access.transaction.startup.company_name,
                'dashboard_url': dashboard_url,
                'year': datetime.now().year,
                **get_theme_context()  # Include theme colors
            }
            
            subject = f"Permission Update - {access.transaction.startup.company_name}"
            
            # Render HTML email
            html_message = render_to_string('emails/permission_change_notification.html', context)
            
            # Render plain text email
            plain_message = render_to_string('emails/permission_change_notification.txt', context)
            
            send_mail(
                subject=subject,
                message=plain_message,
                from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@waafir.com'),
                recipient_list=[access.investor.owner.email],
                html_message=html_message,
                fail_silently=True  # Don't fail the main operation if email fails
            )
            
        except Exception as e:
            logger.error(f"Failed to send permission change email: {str(e)}")
            # Don't raise exception - email failure shouldn't break permission changes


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
    login_url = 'login'
    context_object_name = 'transaction'
    
    def get_object(self, queryset=None):
        """
        Override get_object to handle the case where a transaction with the ID doesn't exist
        """
        if queryset is None:
            queryset = self.get_queryset()
        
        pk = self.kwargs.get('pk')
        
        try:
            # Get the single item from the filtered queryset
            obj = queryset.get(pk=pk)
            return obj
        except (Transaction.DoesNotExist, ValueError):
            # If the object doesn't exist or pk is invalid, render 404 page
            from django.http import Http404
            raise Http404(f"No Transaction found matching the ID '{pk}'")

    def dispatch(self, request, *args, **kwargs):
        from django.http import Http404
        
        try:
            # First, check if user is authenticated - if not, let LoginRequiredMixin handle it
            if not request.user.is_authenticated:
                return super().dispatch(request, *args, **kwargs)
                
            # Check if user's active profile is an investor
            active_profile_id = request.session.get('active_business_profile_id')
            
            if active_profile_id:
                try:
                    # Get the active business profile
                    from ..models import UserBusinessProfile
                    active_business_profile = UserBusinessProfile.objects.select_related(
                        'business_profile'
                    ).get(
                        id=active_profile_id,
                        user=request.user
                    )
                    
                    # If user's active profile is an investor, redirect to investor transaction dashboard
                    if active_business_profile.business_profile.is_investor():
                        # Get the transaction ID from kwargs
                        pk = kwargs.get('pk')
                        if pk:
                            # Check if user has access to this transaction as an investor
                            from ..models import TransactionAccess
                            has_access = TransactionAccess.objects.filter(
                                transaction_id=pk,
                                investor=active_business_profile.business_profile,
                                invitation_accepted=True
                            ).exists()
                            
                            if has_access:
                                # Redirect to investor view of this specific transaction
                                messages.info(request, "You've been redirected to the investor view of this transaction.")
                                return redirect('investor-transaction-detail', pk=pk)
                        
                        # If no transaction ID or no access, redirect to general investor dashboard
                        messages.info(request, "Investor profiles cannot access the startup transaction pages. You've been redirected to the investor transaction dashboard.")
                        return redirect('investor-transaction-dashboard')
                except (UserBusinessProfile.DoesNotExist, ValueError, TypeError):
                    # If there's an error fetching the profile, continue to the view
                    pass
                    
            # Validate transaction ID before proceeding
            pk = kwargs.get('pk')
            if pk:
                try:
                    # Just check if the transaction exists and is accessible to this user
                    # If this fails, it will raise Transaction.DoesNotExist which we'll catch
                    transaction = self.get_queryset().get(pk=pk)
                except (Transaction.DoesNotExist, ValueError):
                    # If transaction doesn't exist or ID is invalid, raise 404
                    raise Http404(f"No Transaction found matching the ID '{pk}'")
                    
            return super().dispatch(request, *args, **kwargs)
            
        except Http404:
            # Explicitly handle Http404 to ensure it returns a 404 response
            from django.shortcuts import render
            return render(request, '404.html', status=404)

    def get_queryset(self):
        """
        Filter transactions based on user's access to the active business profile.
        Shows transactions for:
        1. The active startup where the user has any role (owner, admin, editor, viewer)
        2. Transactions where the user has investor access (if active profile is investor)
        """
        from core.utils.profile_utils import get_active_business_profile
        
        # Initialize error message attribute for toast notifications
        self._queryset_error_message = None
        
        try:
            user = self.request.user
            
            # Get the active business profile from session
            active_profile = get_active_business_profile(self.request)
            
            if not active_profile:
                # If no active profile, set error message and return empty queryset
                self._queryset_error_message = "No active business profile found. Please select a profile to view transactions."
                return Transaction.objects.none()
            
            # Check if business_profile exists before accessing it
            if not active_profile.business_profile:
                logger.warning(f"User {user.id} has active profile without business_profile")
                self._queryset_error_message = "Your business profile is not properly configured. Please contact support."
                return Transaction.objects.none()
            
            # Check if the active profile is an investor
            if active_profile.business_profile.is_investor():
                # For investors, show transactions they have access to
                return Transaction.objects.filter(
                    access_permissions__investor=active_profile.business_profile,
                    access_permissions__invitation_accepted=True
                ).distinct()
            else:
                # For startups, show transactions for the active business profile
                return Transaction.objects.filter(
                    startup=active_profile.business_profile
                ).distinct()
                
        except AttributeError as e:
            # Handle cases where business_profile or its methods are not available
            logger.error(f"AttributeError in get_queryset for user {getattr(self.request, 'user', 'unknown')}: {str(e)}")
            self._queryset_error_message = "There was an issue loading your profile. Please try again or contact support."
            return Transaction.objects.none()
        except Exception as e:
            # Catch any other unexpected exceptions and log them
            logger.error(f"Unexpected error in get_queryset: {str(e)}")
            self._queryset_error_message = "An unexpected error occurred while loading transactions. Please try again."
            return Transaction.objects.none()
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        transaction = self.object
        
        # Pass any error message from get_queryset for toast notification
        if hasattr(self, '_queryset_error_message') and self._queryset_error_message:
            context['toast_error_message'] = self._queryset_error_message
        
        # Check if KYC is required for the startup business profile
        kyc_required = transaction.startup.requires_kyc
        context['kyc_required'] = kyc_required
        
        # Check KYC completion status for startup owner
        has_completed_kyc = transaction.startup.owner.has_completed_kyc
        context['has_completed_kyc'] = has_completed_kyc
        
        # Check if user can modify transactions (owners, admins, editors can, viewers cannot)
        context['can_modify_transactions'] = can_modify_transaction_attributes(self.request.user, transaction.startup)
        
        # Calculate progress percentage
        if transaction.target_size and transaction.target_size > 0:
            progress = (transaction.total_commitment_size / transaction.target_size) * 100
            # Ensure non-zero commitments show at least 1% progress to make them visible
            if transaction.total_commitment_size > 0 and progress < 1:
                context['progress_percentage'] = 1  # Minimum 1% for visibility
            else:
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

            # Always get all transaction documents and existing_document_ids
            transaction_docs = transaction.documents.select_related(
                'document',
                'document__parent',
                'uploaded_by'
            ).all()
            existing_document_ids = set(doc.document.id for doc in transaction_docs)

            # Get all accepted investor accesses for permission checking
            investor_accesses = transaction.access_permissions.filter(invitation_accepted=True)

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
                            
                            # Add custom permission information for each document
                            doc.has_custom_permissions = False
                            for access in investor_accesses:
                                try:
                                    effective_perms = access.get_effective_document_permissions(doc.document)
                                    if effective_perms and not effective_perms.get('is_inherited', True):
                                        doc.has_custom_permissions = True
                                        break
                                except Exception as e:
                                    logger.warning(f"Error checking permissions for document {doc.document.id}: {str(e)}")
                            
                            # Add favorite status (scoped to transaction's business profile)
                            doc.document.is_favorite = Favorite.objects.filter(
                                user=self.request.user,
                                document=doc.document,
                                business_profile=transaction.startup
                            ).exists()
                            
                            results.append(doc)
                        if doc.document.is_folder:
                            results += recursive_transaction_docs_with_paths(transaction_docs, doc.document, query)
                return results

            # --- Search Logic ---
            q = self.request.GET.get('q', '').strip()
            is_search = bool(q)
            page_obj = None
            if is_search:
                # Recursive search from current_folder (or root)
                search_results = recursive_transaction_docs_with_paths(transaction_docs, current_folder, q)
                # Sort: folders first, then files alphabetically
                search_results.sort(
                    key=lambda x: (
                        not x.document.is_folder,
                        x.document.document_name.lower()
                    )
                )
                # Paginate
                paginator = Paginator(search_results, 10)
                page_number = self.request.GET.get('page')
                try:
                    page_obj = paginator.page(page_number)
                except PageNotAnInteger:
                    page_obj = paginator.page(1)
                except EmptyPage:
                    page_obj = paginator.page(paginator.num_pages)
                context.update({
                    'current_folder': current_folder,
                    'breadcrumbs': breadcrumbs,
                    'current_folder_docs': page_obj.object_list,
                    'is_search': True,
                    'page_obj': page_obj,
                    'q': q,
                })
            else:
                # Filter documents based on current folder
                current_folder_docs = [
                    doc for doc in transaction_docs 
                    if doc.document.parent == current_folder
                ]
                
                # Add custom permission information and favorite status for each document
                for doc in current_folder_docs:
                    doc.has_custom_permissions = False
                    for access in investor_accesses:
                        try:
                            effective_perms = access.get_effective_document_permissions(doc.document)
                            if effective_perms and not effective_perms.get('is_inherited', True):
                                doc.has_custom_permissions = True
                                break
                        except Exception as e:
                            logger.warning(f"Error checking permissions for document {doc.document.id}: {str(e)}")
                    
                    # Add favorite status (scoped to transaction's business profile)
                    doc.document.is_favorite = Favorite.objects.filter(
                        user=self.request.user,
                        document=doc.document,
                        business_profile=transaction.startup
                    ).exists()
                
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
                    'is_search': False,
                })

            # For the Add Documents modal
            if hasattr(transaction.startup, 'dataroom') and transaction.startup.dataroom:
                # Get all documents and folders in current directory
                base_query = Document.objects.filter(
                    dataroom=transaction.startup.dataroom,
                    parent=current_folder,
                    archived=False
                )
                
                # Get folders first
                folders = base_query.filter(is_folder=True).order_by('document_name')
                
                # Get available documents (not already in transaction) with version info
                available_documents = base_query.filter(
                    is_folder=False,
                    archived=False
                ).exclude(
                    id__in=existing_document_ids
                ).select_related('latest_version').order_by('document_name')
                
                # Get all documents in the folder (including those already in transaction) with version info
                all_folder_documents = base_query.filter(
                    is_folder=False
                ).select_related('latest_version').order_by('document_name')
                
                context.update({
                    'folders': folders,
                    'available_documents': available_documents,
                    'all_folder_documents': all_folder_documents,
                    'existing_document_ids': existing_document_ids,
                })
                
                # Get only folders that are already part of this transaction
                transaction_folder_ids = set(
                    doc.document.id for doc in transaction_docs 
                    if doc.document.is_folder
                )
                
                # Filter to only show transaction-specific folders
                transaction_folders = Document.objects.filter(
                    id__in=transaction_folder_ids,
                    is_folder=True
                ).order_by('document_name')
                
                # Convert to list of tuples [value, label] for select-input component
                # Only include folders if there are any in the transaction
                all_folders_options = [
                    (folder.id, folder.document_name) 
                    for folder in transaction_folders
                ]
                
                context['all_folders'] = transaction_folders
                context['all_folders_options'] = all_folders_options
            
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
        
        # Add this after context is built and transaction is available
        context['has_accepted_investor'] = transaction.access_permissions.filter(invitation_accepted=True).exists()
        
        # Add investor data for the investor management tab
        accepted_investors = []
        pending_investors = []
        
        for access in transaction.access_permissions.all():
            if access.invitation_accepted:
                # For accepted investors, get the user data
                if access.investor and access.investor.owner:
                    accepted_investors.append({
                        'access': access,
                        'user': access.investor.owner,
                        'investor': access.investor,
                        'commitment_amount': getattr(access, 'commitment_amount', 0),
                        'can_download': access.can_download,
                        'can_edit': access.can_edit,
                        'invited_by': access.granted_by,
                        'created_at': access.created_at
                    })
            else:
                # For pending invitations
                pending_investors.append({
                    'access': access,
                    'email': access.email,
                    'company_name': access.investor.company_name if access.investor else 'Pending Registration',
                    'owner_name': access.investor.owner.get_full_name() if access.investor and access.investor.owner else 'Pending Registration',
                    'phone': access.investor.owner.phone_number if access.investor and access.investor.owner else None,
                    'invited_by': access.granted_by,
                    'created_at': access.created_at
                })
        
        context['accepted_investors'] = accepted_investors
        context['pending_investors'] = pending_investors
        context['investors'] = accepted_investors  # For backward compatibility
        
        # Add investor pagination data (for initial page load only)
        # AJAX pagination will use the API endpoint
        all_investors = accepted_investors + pending_investors
        investor_paginator = Paginator(all_investors, 10)  # 10 items per page
        investor_page_obj = investor_paginator.page(1)  # Always show first page on initial load
        
        context['investor_pagination'] = {
            'current_page': investor_page_obj.number,
            'total_pages': investor_paginator.num_pages,
            'has_previous': investor_page_obj.has_previous(),
            'has_next': investor_page_obj.has_next(),
            'previous_page_number': investor_page_obj.previous_page_number() if investor_page_obj.has_previous() else None,
            'next_page_number': investor_page_obj.next_page_number() if investor_page_obj.has_next() else None,
            'start_index': investor_page_obj.start_index(),
            'end_index': investor_page_obj.end_index(),
            'total_items': investor_paginator.count,
            'page_range': list(investor_paginator.page_range),
        }
        
        # Add commitments data (for initial page load only)
        # AJAX pagination will use the API endpoint
        from ..models import InvestorCommitment
        commitments = InvestorCommitment.objects.filter(
            transaction=transaction
        ).select_related('investor', 'investor__owner').order_by('-commitment_date', '-created_at')
        
        # Paginate commitments
        paginator = Paginator(commitments, 10)  # 10 items per page
        page_obj = paginator.page(1)  # Always show first page on initial load
        
        context['commitments'] = page_obj
        context['pagination'] = {
            'current_page': page_obj.number,
            'total_pages': paginator.num_pages,
            'has_previous': page_obj.has_previous(),
            'has_next': page_obj.has_next(),
            'previous_page_number': page_obj.previous_page_number() if page_obj.has_previous() else None,
            'next_page_number': page_obj.next_page_number() if page_obj.has_next() else None,
            'start_index': page_obj.start_index(),
            'end_index': page_obj.end_index(),
            'total_items': paginator.count,
            'page_range': list(paginator.page_range),
        }
        context['search_query'] = ''  # Empty for initial load
        
        # Add version requests data (for initial page load only)
        # AJAX pagination will use the API endpoint
        from ..models.document_version_request import DocumentVersionRequest
        version_requests = DocumentVersionRequest.objects.filter(
            transaction=transaction
        ).select_related(
            'document', 
            'requested_by', 
            'approved_by', 
            'rejected_by'
        ).order_by('-created_at')
        
        # Paginate version requests
        version_requests_paginator = Paginator(version_requests, 10)  # 10 items per page
        version_requests_page_obj = version_requests_paginator.page(1)  # Always show first page on initial load
        
        context['version_requests'] = version_requests_page_obj
        context['version_requests_pagination'] = {
            'current_page': version_requests_page_obj.number,
            'total_pages': version_requests_paginator.num_pages,
            'has_previous': version_requests_page_obj.has_previous(),
            'has_next': version_requests_page_obj.has_next(),
            'previous_page_number': version_requests_page_obj.previous_page_number() if version_requests_page_obj.has_previous() else None,
            'next_page_number': version_requests_page_obj.next_page_number() if version_requests_page_obj.has_next() else None,
            'start_index': version_requests_page_obj.start_index(),
            'end_index': version_requests_page_obj.end_index(),
            'total_items': version_requests_paginator.count,
            'page_range': list(version_requests_paginator.page_range),
        }
        context['version_requests_search_query'] = ''  # Empty for initial load
        
        return context

    def get_template_names(self):
        """Return different template for modal view and AJAX search"""
        if self.request.GET.get('modal') == 'add_documents':
            # If it's an AJAX request, return only the modal content template
            if self.request.GET.get('ajax') == 'true' or self.request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return ['transactions/includes/modal_folder_content.html']
            return ['transactions/includes/transaction_content.html']
        # AJAX search for documents table only
        if self.request.headers.get('X-Requested-With') == 'XMLHttpRequest' and self.request.GET.get('q'):
            return ['transactions/includes/transaction_content.html']
        return [self.template_name]

class InvestorTransactionViewSet(LoginRequiredMixin, viewsets.ReadOnlyModelViewSet):
    """
    ViewSet for investors to view transactions they have access to.
    Investors cannot create, update, or delete transactions.
    """
    serializer_class = TransactionSerializer
    permission_classes = [permissions.IsAuthenticated]
    template_name = 'transactions/investor/detail.html'
    list_template_name = 'transactions/investor/list.html'
    login_url = 'login'
    renderer_classes = [JSONRenderer, TemplateHTMLRenderer]
    basename = 'investor-transaction'

    @classmethod
    def as_view(cls, actions=None, **initkwargs):
        """
        Override as_view to ensure CSRF protection is applied correctly for HTML form submissions
        """
        if actions is None:
            actions = {}
        
        # Ensure we're passing actions correctly to the parent class
        view = super(InvestorTransactionViewSet, cls).as_view(actions, **initkwargs)
        
        from django.views.decorators.csrf import csrf_protect
        from django.utils.decorators import method_decorator
        
        # Apply CSRF protection to ensure POST requests are protected
        return method_decorator(csrf_protect)(view)

    def dispatch(self, request, *args, **kwargs):
        from django.http import Http404
        try:
            # First, check if user is authenticated - if not, let LoginRequiredMixin handle it
            if not request.user.is_authenticated:
                return super().dispatch(request, *args, **kwargs)
            
            # Attempt to resolve the URL to get the view function and args
            resolved = resolve(request.path_info)
            view_name = resolved.view_name if hasattr(resolved, 'view_name') else ""
            
            # Check if this is specifically the accept-invitation URL pattern
            is_accept_invitation = view_name == 'investor-transaction-accept'
            
            # Get action and pk
            pk = kwargs.get('pk')
            action = getattr(self, 'action', None)
            is_list = action == 'list' if action else (request.method == 'GET' and not pk)
            
            if pk and not is_list and not is_accept_invitation:
                try:
                    # Just validate the ID format before continuing
                    # Handle pk as either string or int
                    if isinstance(pk, str) and not pk.isdigit():
                        raise ValueError("Invalid transaction ID format")
                except (ValueError, AttributeError) as e:
                    # If the ID isn't valid, return 404
                    if self._is_html_renderer(request):
                        messages.error(request, "Transaction not found.")
                        return redirect('investor-transaction-dashboard')
                    raise Http404(f"No Transaction found matching the ID '{pk}'")
                    
            return super().dispatch(request, *args, **kwargs)
        
        except Http404:
            # Handle Http404 exceptions
            if self._is_html_renderer(request):
                messages.error(request, "Transaction not found or you don't have access to it.")
                return redirect('investor-transaction-dashboard')
            # For API requests, let DRF handle it
            raise
    
    def _is_html_renderer(self, request):
        """Helper method to check if request is expecting HTML response"""
        if hasattr(request, 'accepted_renderer'):
            return isinstance(request.accepted_renderer, TemplateHTMLRenderer)
        # If we're in a standard Django view context (not DRF), check Accept header
        accept_header = request.META.get('HTTP_ACCEPT', '')
        return 'text/html' in accept_header

    def get_queryset(self):
        """Filter transactions based on user's investor profile access permissions"""
        # Get active business profile from session (same pattern as InvestorTransactionDashboardView)
        from core.utils.profile_utils import get_active_business_profile
        user_business_profile = get_active_business_profile(self.request)
        
        # Fallback to first profile if no active profile is set
        if not user_business_profile:
            from ..models import UserBusinessProfile
            user_business_profile = UserBusinessProfile.objects.filter(
                user=self.request.user
            ).select_related('business_profile').first()
        
        # If user has an active investor profile, show transactions they have access to
        if user_business_profile and user_business_profile.business_profile.is_investor():
            return Transaction.objects.filter(
                access_permissions__investor=user_business_profile.business_profile,
                access_permissions__invitation_accepted=True,
                id__isnull=False  # Ensure transaction has a valid ID
            ).distinct()
        return Transaction.objects.none()
    
    def get_object(self):
        """
        Override get_object to handle the case where a transaction with the ID doesn't exist
        """
        queryset = self.filter_queryset(self.get_queryset())
        
        pk = self.kwargs.get('pk')
        
        try:
            # Get the single item from the filtered queryset
            obj = queryset.get(pk=pk)
            return obj
        except (Transaction.DoesNotExist, ValueError):
            # If the object doesn't exist or pk is invalid, render 404 page
            from django.http import Http404
            raise Http404(f"No Transaction found matching the ID '{pk}'")
    
    def get_renderer_context(self):
        """
        Add common template context variables
        """
        context = super().get_renderer_context()
        context['menu_active'] = 'investor_transactions'
        return context
    
    def list(self, request, *args, **kwargs):
        """List transactions accessible to the current investor"""
        queryset = self.get_queryset()
        
        if self._is_html_renderer(request):
            return render(request, self.list_template_name, {
                'transactions': queryset,
                'page_title': 'My Transactions',
                'menu_active': 'investor_transactions'
            })
        
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)
    
    def retrieve(self, request, *args, **kwargs):
        """
        Override retrieve to handle HTML rendering and JSON responses.
        """
        from django.http import Http404
        from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
        try:
            instance = self.get_object()
            if self._is_html_renderer(request):
                # Get active business profile from session
                from core.utils.profile_utils import get_active_business_profile
                user_business_profile = get_active_business_profile(request)
                
                # Fallback to first profile if no active profile is set
                if not user_business_profile:
                    user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
                if user_business_profile and user_business_profile.business_profile:
                    transaction_access = TransactionAccess.objects.filter(
                        transaction=instance,
                        investor=user_business_profile.business_profile
                    ).first()
                else:
                    transaction_access = None

                # Get current folder from query params
                current_folder_id = request.GET.get('folder')
                current_folder = None
                if current_folder_id:
                    try:
                        current_folder = Document.objects.get(id=current_folder_id, is_folder=True)
                    except Document.DoesNotExist:
                        pass
                # Build breadcrumb trail
                breadcrumbs = []
                if current_folder:
                    folder = current_folder
                    while folder:
                        breadcrumbs.insert(0, folder)
                        folder = folder.parent

                # Helper function to add permissions to documents
                def add_permissions_to_documents(docs, transaction_access):
                    """Add effective permissions to each document"""
                    enhanced_docs = []
                    for doc in docs:
                        # Get effective permissions for this document
                        if transaction_access:
                            effective_perms = transaction_access.get_effective_document_permissions(doc.document)
                        else:
                            effective_perms = None
                        
                        # Add permissions as an attribute to the document object
                        doc.effective_permissions = effective_perms
                        enhanced_docs.append(doc)
                    
                    return enhanced_docs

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
                    documents = TransactionDocument.objects.filter(
                        transaction=instance,
                        is_latest=True
                    ).select_related('document', 'document__parent').order_by('document__is_folder', 'document__document_name')
                    search_results = recursive_transaction_docs_with_paths(documents, current_folder, q)
                    search_results.sort(
                        key=lambda x: (
                            not x.document.is_folder,
                            x.document.document_name.lower()
                        )
                    )
                    
                    # Add permissions to search results
                    search_results_with_perms = add_permissions_to_documents(search_results, transaction_access)
                    
                    paginator = Paginator(search_results_with_perms, 10)
                    page_number = request.GET.get('page')
                    try:
                        page_obj = paginator.page(page_number)
                    except PageNotAnInteger:
                        page_obj = paginator.page(1)
                    except EmptyPage:
                        page_obj = paginator.page(paginator.num_pages)
                    context = {
                        'transaction': instance,
                        'access': transaction_access,
                        'root_documents': page_obj.object_list,
                        'current_folder': current_folder,
                        'breadcrumbs': breadcrumbs,
                        'investor_kyc_complete': request.user.has_completed_kyc,
                        'investor_profile_complete': True,  # Simplified for now
                        'page_title': instance.startup.company_name,
                        'menu_active': 'investor_transactions',
                        'is_search': True,
                        'page_obj': page_obj,
                        'q': q,
                    }
                else:
                    # Get transaction documents for current folder only
                    documents = TransactionDocument.objects.filter(
                        transaction=instance,
                        is_latest=True,  # Only get latest versions
                        document__parent=current_folder  # Filter by current folder
                    ).select_related('document').order_by('document__is_folder', 'document__document_name')
                    
                    # Add permissions to documents
                    documents_with_perms = add_permissions_to_documents(documents, transaction_access)
                    
                    context = {
                        'transaction': instance,
                        'access': transaction_access,
                        'root_documents': documents_with_perms,
                        'current_folder': current_folder,
                        'breadcrumbs': breadcrumbs,
                        'investor_kyc_complete': request.user.has_completed_kyc,
                        'investor_profile_complete': True,  # Simplified for now
                        'page_title': instance.startup.company_name,
                        'menu_active': 'investor_transactions',
                        'is_search': False,
                        'q': q,
                        'page_obj': page_obj,

                    }

                return render(request, self.template_name, context)
            
            # For API requests, return JSON
            serializer = self.get_serializer(instance)
            return Response(serializer.data)
            
        except Http404:
            if self._is_html_renderer(request):
                messages.error(request, "Transaction not found or you don't have access to it.")
                return redirect('investor-transaction-dashboard')
            raise

    @action(detail=True, methods=['get'])
    def preview_document(self, request, pk=None, document_id=None):
        """Preview a document from an investor transaction context"""
        import logging
        logger = logging.getLogger(__name__)
        
        try:
            # Ensure document_id is a valid UUID
            try:
                # If it's a string, try to convert it to UUID
                if isinstance(document_id, str):
                    import uuid
                    document_id = uuid.UUID(document_id)
                # If it's already a UUID object, use it as is
            except (ValueError, TypeError, AttributeError) as e:
                logger.error(f"Invalid document_id format: {document_id}, Error: {str(e)}")
                messages.error(request, 'Invalid document ID format.')
                return redirect('investor-transaction-detail', pk=pk)
            
            transaction = self.get_object()
            
            # Get active business profile from session
            from core.utils.profile_utils import get_active_business_profile
            user_business_profile = get_active_business_profile(request)
            
            # Fallback to first profile if no active profile is set
            if not user_business_profile:
                user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
            
            # Check if user has access to the transaction as an investor
            if not user_business_profile or not user_business_profile.business_profile:
                logger.warning(f"User {request.user.id} has no business profile")
                messages.error(request, 'You need a business profile to access this transaction.')
                return redirect('investor-transaction-detail', pk=pk)
            
            transaction_access = TransactionAccess.objects.filter(
                transaction=transaction,
                investor=user_business_profile.business_profile,
                can_view=True,
                invitation_accepted=True
            ).first()
            
            if not transaction_access:
                logger.warning(f"Access denied for user {request.user.id} to transaction {transaction.id}")
                messages.error(request, 'You do not have permission to view documents in this transaction.')
                return redirect('investor-transaction-detail', pk=transaction.pk)
            
            # Check if document exists in transaction
            try:
                transaction_document = TransactionDocument.objects.get(
                    transaction=transaction,
                    document_id=document_id
                )
            except TransactionDocument.DoesNotExist:
                logger.error(f"Document {document_id} not found in transaction {transaction.id}")
                messages.error(request, 'Document not found in this transaction.')
                return redirect('investor-transaction-detail', pk=transaction.pk)
            except Exception as e:
                logger.error(f"Error finding transaction document: {str(e)}")
                messages.error(request, f'Error finding document in transaction: {str(e)}')
                return redirect('investor-transaction-detail', pk=transaction.pk)
            
            # Redirect to the document preview view with specific version in URL
            try:
                # First, set the transaction_document attribute on the request (as backup)
                request.transaction_document = transaction_document
                
                # Create a URL with the specific version parameter
                from django.urls import reverse
                preview_url = reverse('document_preview', kwargs={'document_id': document_id})
                preview_url = f"{preview_url}?version={transaction_document.version}&from_transaction={transaction.id}"
                
                return redirect(preview_url)
            except Exception as e:
                logger.exception(f"Error creating preview URL: {str(e)}")
                messages.error(request, f'Error previewing document: {str(e)}')
                return redirect('investor-transaction-detail', pk=transaction.pk)
                
        except Exception as e:
            logger.exception(f"Unhandled exception in preview_document: {str(e)}")
            messages.error(request, f'An error occurred: {str(e)}')
            return redirect('investor-transaction-detail', pk=transaction.pk)

    @action(detail=True, methods=['get', 'post'])
    def download_document(self, request, pk=None, document_id=None):
        """Download a document from an investor transaction context"""
        import logging
        logger = logging.getLogger(__name__)
        
        try:
            try:
                transaction = self.get_object()
            except Exception as e:
                logger.error(f"Error getting transaction: {str(e)}")
                return redirect('dashboard')
            
            # Get active business profile from session
            from core.utils.profile_utils import get_active_business_profile
            user_business_profile = get_active_business_profile(request)
            
            # Fallback to first profile if no active profile is set
            if not user_business_profile:
                user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
            
            # Check if user has access to the transaction as an investor
            if not user_business_profile or not user_business_profile.business_profile:
                messages.error(request, 'You need a business profile to access this transaction.')
                return redirect('investor-transaction-detail', pk=pk)
            
            transaction_access = TransactionAccess.objects.filter(
                transaction=transaction,
                investor=user_business_profile.business_profile,
                invitation_accepted=True
            ).first()
            if not transaction_access:
                messages.error(request, 'You do not have access to this transaction.')
                return redirect('investor-transaction-detail', pk=transaction.pk)
            
            # Get the document through transaction
            try:
                transaction_document = TransactionDocument.objects.get(
                    transaction=transaction,
                    document_id=document_id
                )
                document = transaction_document.document
            except TransactionDocument.DoesNotExist:
                messages.error(request, 'Document not found in this transaction.')
                return redirect('investor-transaction-detail', pk=transaction.pk)
            
            # Check granular permissions for this specific document
            effective_permissions = transaction_access.get_effective_document_permissions(document)
            if not effective_permissions or not effective_permissions.get('can_download', False):
                logger.warning(f"Download permission denied for user {request.user.id} on document {document_id} in transaction {transaction.id}")
                messages.error(request, 'You do not have permission to download this document.')
                return redirect('investor-transaction-detail', pk=transaction.pk)
            
            
            LogEntry.objects.create(
                actor=request.user,
                action=3,  # Access action
                content_type=ContentType.objects.get_for_model(Document),
                object_id=None,  # Convert UUID to string
                object_repr=f"Downloaded document: {document.document_name}"
            )
            
            try:
                # Get the specific version of the document from the transaction
                version_to_use = transaction_document.version
                document_version = document.versions.filter(version_number=version_to_use).first()
                
                if not document_version:
                    logger.error(f"Document version {version_to_use} not found for document {document_id}")
                    messages.error(request, 'Document version not found.')
                    return redirect('investor-transaction-detail', pk=transaction.pk)
                
                # Check if document type supports watermarking
                view_as_pdf = can_be_converted_to_pdf(document.document_type)
                if view_as_pdf:
                    if document.document_type == 'application/xlsx' or document.document_type == 'application/xls':
                        watermarked_content, watermarked_url, watermark_success, watermark_error = process_excel_with_watermark(file_content, user_info)
                    
                    # Use watermarking for supported document types
                    try:
                        # Generate a unique cache key for this transaction document download
                        cache_key = f'watermarked_transaction_download_{document.id}_v{version_to_use}_t{transaction.id}'
                        
                        # Import the watermarking function from dataroom views
                        from core.views.dataroom import process_document_for_watermarking
                        
                        # Process document for watermarking
                        watermarked_content, watermarked_url, watermark_success, watermark_error = process_document_for_watermarking(
                            document, document_version, request, cache_key
                        )
                        
                        if not watermark_success:
                            logger.error(f"Failed to process document {document_id} for watermarked download: {watermark_error}")
                            messages.error(request, f'Failed to process document for download: {watermark_error}')
                            return redirect('investor-transaction-detail', pk=transaction.pk)
                        
                        # For direct requests, return the watermarked content
                        filename = f"{document.document_name}"
                        
                        # Determine the correct content type
                        if document.document_type == 'application/pdf':
                            content_type = 'application/pdf'
                        elif document.document_type.startswith('image/'):
                            content_type = document.document_type
                        else:
                            # For converted documents (DOCX, TXT, etc.), they become PDF
                            content_type = 'application/pdf'
                            # Update filename to reflect PDF conversion
                            if not filename.lower().endswith('.pdf'):
                                filename = f"{filename}.pdf"
                        
                        response = HttpResponse(watermarked_content, content_type=content_type)
                        response['Content-Disposition'] = f'attachment; filename="{filename}"'
                        return response
                        
                    except Exception as e:
                        logger.error(f"Error in watermarked download for document {document_id}: {str(e)}")
                        messages.error(request, f'Error processing document for download: {str(e)}')
                        return redirect('investor-transaction-detail', pk=transaction.pk)
                
                else:
                    # For unsupported document types, use regular download
                    s3_expiration = getattr(settings, 'S3_PRESIGNED_URL_EXPIRATION', 3600)  # Default 1 hour
                    success, result = generate_presigned_url(
                        document_version.document_path,
                        expiration=s3_expiration,
                        file_name=document.document_name,
                        content_disposition='attachment'  # Force download instead of display
                    )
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
                        
                        filename = f"{document.document_name}"
                        content_type = document.document_type
                        response = HttpResponse(watermarked_content, content_type=content_type)
                        response['Content-Disposition'] = f'attachment; filename="{filename}"'
                        return response
                        
                    if not success:
                        logger.error(f"Failed to generate download URL for document {document.id}: {result}")
                        messages.error(request, 'Failed to generate download URL.')
                        return redirect('investor-transaction-detail', pk=transaction.pk)
                    
                    # For direct requests, redirect to the pre-signed URL
                    return redirect(result)
                    
            except Exception as e:
                logger.error(f"Error serving document: {str(e)}")
                messages.error(request, 'Error downloading document.')
                return redirect('investor-transaction-detail', pk=transaction.pk)
                
        except Exception as e:
            logger.exception(f"Unhandled exception in download_document: {str(e)}")
            messages.error(request, f'An error occurred: {str(e)}')
            return redirect('investor-transaction-detail', pk=transaction.pk)

    @action(detail=True, methods=['post'])
    def add_commitment(self, request, pk=None):
        """Add an investment commitment to a transaction"""
        import logging
        from decimal import Decimal, InvalidOperation
        from django.core.mail import send_mail
        from django.template.loader import render_to_string
        from django.conf import settings
        from django.urls import reverse
        from django.http import JsonResponse
        
        logger = logging.getLogger(__name__)
        
        try:
            transaction = self.get_object()
            is_ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest'
            
            # Get active business profile from session (same pattern as InvestorTransactionDashboardView)
            from core.utils.profile_utils import get_active_business_profile
            user_business_profile = get_active_business_profile(request)
            
            # Fallback to first profile if no active profile is set
            if not user_business_profile:
                user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
            
            # Check if user has access to the transaction
            if not user_business_profile or not user_business_profile.business_profile:
                error_msg = 'You need a business profile to make commitments.'
                if is_ajax:
                    return JsonResponse({'success': False, 'error': error_msg}, status=403)
                messages.error(request, error_msg)
                return redirect('investor-transaction-detail', pk=transaction.pk)
            
            transaction_access = TransactionAccess.objects.filter(
                transaction=transaction,
                investor=user_business_profile.business_profile,
                invitation_accepted=True
            ).first()
            
            if not transaction_access:
                error_msg = 'You do not have access to this transaction.'
                if is_ajax:
                    return JsonResponse({'success': False, 'error': error_msg}, status=403)
                messages.error(request, error_msg)
                return redirect('investor-transaction-detail', pk=transaction.pk)
            
            # Check if transaction is completed
            if transaction.status == 'COMPLETED':
                error_msg = 'Cannot make commitments to completed transactions.'
                if is_ajax:
                    return JsonResponse({'success': False, 'error': error_msg}, status=400)
                messages.error(request, error_msg)
                return redirect('investor-transaction-detail', pk=transaction.pk)
            
            #---- removed KYC restriction on commitment ----
            # Check if user's profile is complete 
            # if not request.user.has_completed_kyc:
            #     error_msg = 'You must complete your KYC verification before making a commitment.'
            #     if is_ajax:
            #         return JsonResponse({'success': False, 'error': error_msg}, status=403)
            #     messages.error(request, error_msg)
            #     return redirect('investor-transaction-detail', pk=transaction.pk)
            
            # Get form data
            amount = request.POST.get('amount')
            date = request.POST.get('date')
            notes = request.POST.get('notes', '')
            
            if not amount or not date:
                error_msg = 'Amount and date are required.'
                if is_ajax:
                    return JsonResponse({'success': False, 'error': error_msg}, status=400)
                messages.error(request, error_msg)
                return redirect('investor-transaction-detail', pk=transaction.pk)
            
            # Validate amount
            try:
                amount = Decimal(amount)
                if amount <= 0:
                    error_msg = 'Commitment amount must be greater than zero.'
                    if is_ajax:
                        return JsonResponse({'success': False, 'error': error_msg}, status=400)
                    messages.error(request, error_msg)
                    return redirect('investor-transaction-detail', pk=transaction.pk)
            except (ValueError, InvalidOperation, TypeError):
                error_msg = 'Invalid commitment amount.'
                if is_ajax:
                    return JsonResponse({'success': False, 'error': error_msg}, status=400)
                messages.error(request, error_msg)
                return redirect('investor-transaction-detail', pk=transaction.pk)
            
            # Validate date
            try:
                from datetime import datetime
                commitment_date = datetime.strptime(date, '%Y-%m-%d').date()
            except ValueError:
                error_msg = 'Invalid date format. Please use YYYY-MM-DD.'
                if is_ajax:
                    return JsonResponse({'success': False, 'error': error_msg}, status=400)
                messages.error(request, error_msg)
                return redirect('investor-transaction-detail', pk=transaction.pk)
            
            # Create the commitment
            from ..models import InvestorCommitment
            
            commitment = InvestorCommitment.objects.create(
                transaction=transaction,
                investor=user_business_profile.business_profile,
                amount=amount,
                commitment_date=commitment_date,
                notes=notes
            )
            
            # Notify transaction owner via email
            try:
                context = {
                    'transaction': transaction,
                    'investor': user_business_profile.business_profile,
                    'amount': amount,
                    'currency': transaction.currency,
                    'commitment_date': commitment_date,
                    'notes': notes,
                    'url': request.build_absolute_uri(reverse('transaction-detail', kwargs={'pk': transaction.pk}))
                }
                
                subject = f"New investment commitment - {transaction.startup.company_name}"
                html_message = render_to_string('emails/commitment_notification.html', context)
                plain_message = render_to_string('emails/commitment_notification.txt', context)
                
                send_mail(
                    subject=subject,
                    message=plain_message,
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[transaction.owner.email],
                    html_message=html_message
                )
            except Exception as e:
                logger.error(f"Error sending commitment notification email: {str(e)}")
                # Continue even if email fails
            
            success_message = (
                f'Your commitment of {transaction.currency} {amount:,.2f} has been successfully submitted.'
            )
            if is_ajax:
                return JsonResponse({'success': True, 'message': success_message}, status=201)
            messages.success(request, success_message)
            return redirect('investor-transaction-detail', pk=transaction.pk)
            
        except Exception as e:
            logger.exception(f"Error adding commitment: {str(e)}")
            if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                return JsonResponse({'success': False, 'error': f'An error occurred: {str(e)}'}, status=500)
            messages.error(request, f'An error occurred: {str(e)}')
            return redirect('investor-transaction-detail', pk=transaction.pk)

    @action(detail=True, methods=['post'])
    def request_document_version(self, request, pk=None):
        """Request a new version of a document in a transaction"""
        import logging
        logger = logging.getLogger(__name__)
        
        try:
            transaction = self.get_object()
            
            # Get active business profile from session
            from core.utils.profile_utils import get_active_business_profile
            user_business_profile = get_active_business_profile(request)
            
            # Fallback to first profile if no active profile is set
            if not user_business_profile:
                user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
            
            # Check if user has access to the transaction as an investor
            if not user_business_profile or not user_business_profile.business_profile:
                messages.error(request, 'You need a business profile to request document versions.')
                return redirect('investor-transaction-detail', pk=pk)
            
            transaction_access = TransactionAccess.objects.filter(
                transaction=transaction,
                investor=user_business_profile.business_profile,
                invitation_accepted=True
            ).first()
            
            if not transaction_access:
                messages.error(request, 'You do not have access to this transaction.')
                return redirect('investor-transaction-detail', pk=transaction.pk)
            
            # Get form data
            document_id = request.POST.get('document_id')
            reason = request.POST.get('reason')
            notes = request.POST.get('notes', '')
            
            if not document_id or not reason:
                messages.error(request, 'Document ID and reason are required.')
                return redirect('investor-transaction-detail', pk=transaction.pk)
            
            # Validate document exists in transaction
            try:
                transaction_document = TransactionDocument.objects.get(
                    transaction=transaction,
                    document_id=document_id
                )
            except TransactionDocument.DoesNotExist:
                messages.error(request, 'Document not found in this transaction.')
                return redirect('investor-transaction-detail', pk=transaction.pk)
            
            # Create the document version request
            version_request = DocumentVersionRequest.objects.create(
                document=transaction_document.document,
                requester=request.user,
                transaction=transaction,
                reason=reason,
                additional_notes=notes,
                status='PENDING'
            )
            
            # Notify transaction owner via email
            try:
                # Build the document URL for viewing (startup owner uses different URL pattern than investors)
                document_url = request.build_absolute_uri(
                    reverse('transaction-document-preview', kwargs={
                        'pk': transaction.pk,
                        'document_id': transaction_document.document.id
                    })
                )                
                context = {
                    'transaction': transaction,
                    'document': transaction_document.document,
                    'requester': request.user,
                    'requester_company': user_business_profile.business_profile.company_name,
                    'reason': reason,
                    'notes': notes,
                    'document_url': document_url,
                    'url': request.build_absolute_uri(reverse('transaction-detail', kwargs={'pk': transaction.pk}))
                }
                
                subject = f"New document version requested - {transaction.startup.company_name}"
                html_message = render_to_string('emails/document_version_requested.html', context)
                plain_message = render_to_string('emails/document_version_requested.txt', context)
                
                send_mail(
                    subject=subject,
                    message=plain_message,
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[transaction.owner.email],
                    html_message=html_message
                )
            except Exception as e:
                logger.error(f"Error sending document version request email: {str(e)}")
                # Continue even if email fails
            
            messages.success(
                request, 
                f'Your request for a new version of "{transaction_document.document.document_name}" has been submitted.'
            )
            return redirect('investor-transaction-detail', pk=transaction.pk)
            
        except Exception as e:
            logger.exception(f"Error requesting document version: {str(e)}")
            messages.error(request, f'An error occurred: {str(e)}')
            return redirect('investor-transaction-detail', pk=transaction.pk)

class InvestorTransactionDashboardView(LoginRequiredMixin, TemplateView):
    """Dashboard view for investor's transactions with search, pagination, and filtering"""
    template_name = 'transactions/investor/dashboard.html'
    login_url = 'login'
    
    def dispatch(self, request, *args, **kwargs):
        # Handle AJAX requests for pagination and search
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return self.handle_ajax_request(request)
        return super().dispatch(request, *args, **kwargs)
    
    def handle_ajax_request(self, request):
        """Handle AJAX requests for pagination and search"""
        from django.http import JsonResponse
        from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
        from django.db.models import Q
        import logging
        
        logger = logging.getLogger(__name__)
        
        try:
            user = request.user
            
            # Check if user is authenticated
            if not user.is_authenticated:
                return JsonResponse({'error': 'User not authenticated'}, status=401)
            
            # Get active business profile of user
            from core.utils.profile_utils import get_active_business_profile
            user_business_profile = get_active_business_profile(request)
            
            # Fallback to first profile if no active profile is set
            if not user_business_profile:
                user_business_profile = user.user_business_profiles.select_related('business_profile').first()
            
            # Check if user has an investor profile
            if not user_business_profile or not user_business_profile.business_profile.is_investor():
                return JsonResponse({'error': 'User is not an investor'}, status=403)
            
            investor_profile = user_business_profile.business_profile
        except Exception as e:
            logger.error(f"Error in handle_ajax_request - user profile check: {str(e)}", exc_info=True)
            return JsonResponse({'error': f'User profile error: {str(e)}'}, status=500)
        
        try:
            # Get search and filter parameters
            search_query = request.GET.get('search', '')
            status_filter = request.GET.get('status', 'all')
            page_number = request.GET.get('page', 1)
            
            # Base queryset - all transactions the investor has access to
            # Filter out transactions without valid IDs to prevent URL generation errors
            transactions = Transaction.objects.filter(
                access_permissions__investor=investor_profile,
                id__isnull=False  # Ensure transaction has a valid ID
            ).distinct().order_by('-created_at')
        except Exception as e:
            logger.error(f"Error in handle_ajax_request - initial query: {str(e)}", exc_info=True)
            return JsonResponse({'error': f'Database query error: {str(e)}'}, status=500)
        
        # Apply filters
        if status_filter == 'active':
            # Active transactions (accepted invitations with ACTIVE status)
            transactions = transactions.filter(
                access_permissions__investor=investor_profile,
                access_permissions__invitation_accepted=True,
                status='ACTIVE'
            ).distinct()
        elif status_filter == 'pending':
            # Pending invitations (not yet accepted)
            transactions = transactions.filter(
                access_permissions__investor=investor_profile,
                access_permissions__invitation_accepted=False
            ).distinct()
        elif status_filter == 'completed':
            # Completed transactions (accepted invitations with COMPLETED status)
            transactions = transactions.filter(
                access_permissions__investor=investor_profile,
                access_permissions__invitation_accepted=True,
                status='COMPLETED'
            ).distinct()
        else:
            # 'all' shows only accepted invitations (both active and completed)
            # Excludes pending invitations
            transactions = transactions.filter(
                access_permissions__investor=investor_profile,
                access_permissions__invitation_accepted=True
            ).distinct()
        
        # Always exclude archived transactions for investors
        transactions = transactions.exclude(status='ARCHIVED')
        
        try:
            # Apply search filter
            if search_query:
                transactions = transactions.filter(
                    Q(startup__company_name__icontains=search_query) |
                    Q(transaction_type__icontains=search_query) |
                    Q(custom_transaction_type__icontains=search_query) |
                    Q(currency__icontains=search_query) |
                    Q(startup__business_segment__icontains=search_query)
                )
            
            # Paginate the results
            paginator = Paginator(transactions, 10)  # 10 items per page
            try:
                page_obj = paginator.page(page_number)
            except PageNotAnInteger:
                page_obj = paginator.page(1)
            except EmptyPage:
                page_obj = paginator.page(paginator.num_pages)
        except Exception as e:
            logger.error(f"Error in handle_ajax_request - filtering/pagination: {str(e)}", exc_info=True)
            return JsonResponse({'error': f'Filtering/pagination error: {str(e)}'}, status=500)
        
        try:
            # Prepare transactions data
            transactions_data = []
            for transaction in page_obj:
                # Get the access permission for this transaction
                access = transaction.access_permissions.filter(
                    investor=investor_profile
                ).first()
                
                # Determine if this is a pending invitation
                is_pending = access and not access.invitation_accepted
                
                transactions_data.append({
                    'id': transaction.id,
                    'company_name': transaction.startup.company_name,
                    'industry': transaction.startup.business_segment or 'Technology',
                    'transaction_type': transaction.transaction_type,
                    'custom_transaction_type': transaction.custom_transaction_type,
                    'transaction_type_display': transaction.get_transaction_type_display(),
                    'target_size': float(transaction.target_size) if transaction.target_size else 0,
                    'currency': transaction.currency,
                    'created_at': transaction.created_at.isoformat(),
                    'target_closing_date': transaction.target_closing_date.isoformat() if transaction.target_closing_date else None,
                    'status': transaction.status,
                    'status_display': transaction.get_status_display(),
                    'is_pending': is_pending,
                    'invited_by': access.granted_by.get_full_name() if access and access.granted_by else None,
                    'access_id': access.id if access else None,
                })
        except Exception as e:
            logger.error(f"Error in handle_ajax_request - data preparation: {str(e)}", exc_info=True)
            return JsonResponse({'error': f'Data preparation error: {str(e)}'}, status=500)
        
        try:
            pagination_data = {
                'current_page': page_obj.number,
                'total_pages': paginator.num_pages,
                'has_previous': page_obj.has_previous(),
                'has_next': page_obj.has_next(),
                'previous_page_number': page_obj.previous_page_number() if page_obj.has_previous() else None,
                'next_page_number': page_obj.next_page_number() if page_obj.has_next() else None,
                'start_index': page_obj.start_index(),
                'end_index': page_obj.end_index(),
                'total_items': paginator.count,
                'page_range': list(paginator.page_range),
            }
            
            # Check if user can accept invitations (only owners and admins can accept)
            can_accept_invitations = user_business_profile.role in [UserBusinessProfile.UserRole.OWNER]
            
            return JsonResponse({
                'transactions': transactions_data,
                'pagination': pagination_data,
                'can_accept_invitations': can_accept_invitations
            })
        except Exception as e:
            logger.error(f"Error in handle_ajax_request - final response: {str(e)}", exc_info=True)
            return JsonResponse({'error': f'Response error: {str(e)}'}, status=500)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        
        # Check if active profile is investor
        user_business_profile = get_active_business_profile(self.request)
        if not user_business_profile or not user_business_profile.business_profile.is_investor():
            context['is_investor'] = False
            return context
        
        context['is_investor'] = True
        investor_profile = user_business_profile.business_profile
        
        # Check if user can accept invitations (only owners and admins can accept)
        can_accept_invitations = user_business_profile.role in [UserBusinessProfile.UserRole.OWNER, UserBusinessProfile.UserRole.ADMIN]
        context['can_accept_invitations'] = can_accept_invitations
        
        # Get search and filter parameters
        search_query = self.request.GET.get('search', '')
        status_filter = self.request.GET.get('status', 'all')
        page_number = self.request.GET.get('page', 1)
        
        # Base queryset - all transactions the investor has access to
        # Filter out transactions without valid IDs to prevent URL generation errors
        transactions = Transaction.objects.filter(
            access_permissions__investor=investor_profile,
            id__isnull=False  # Ensure transaction has a valid ID
        ).distinct().order_by('-created_at')
        
        # Apply filters
        if status_filter == 'active':
            # Active transactions (accepted invitations with ACTIVE status)
            transactions = transactions.filter(
                access_permissions__investor=investor_profile,
                access_permissions__invitation_accepted=True,
                status='ACTIVE'
            ).distinct()
        elif status_filter == 'pending':
            # Pending invitations (not yet accepted)
            transactions = transactions.filter(
                access_permissions__investor=investor_profile,
                access_permissions__invitation_accepted=False
            ).distinct()
        elif status_filter == 'completed':
            # Completed transactions
            transactions = transactions.filter(
                access_permissions__investor=investor_profile,
                access_permissions__invitation_accepted=True,
                status='COMPLETED'
            ).distinct()
        else:
            # 'all' shows only accepted invitations (both active and completed)
            # Excludes pending invitations
            transactions = transactions.filter(
                access_permissions__investor=investor_profile,
                access_permissions__invitation_accepted=True
            ).distinct()
        
        # Always exclude archived transactions for investors
        transactions = transactions.exclude(status='ARCHIVED')
        
        # Apply search filter
        if search_query:
            from django.db.models import Q
            transactions = transactions.filter(
                Q(startup__company_name__icontains=search_query) |
                Q(transaction_type__icontains=search_query) |
                Q(custom_transaction_type__icontains=search_query) |
                Q(currency__icontains=search_query) |
                Q(startup__industry__icontains=search_query)
            )
        
        # Paginate the results
        from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
        paginator = Paginator(transactions, 10)  # 10 items per page
        try:
            page_obj = paginator.page(page_number)
        except PageNotAnInteger:
            page_obj = paginator.page(1)
        except EmptyPage:
            page_obj = paginator.page(paginator.num_pages)
        
        # Add pagination context
        context['transactions'] = page_obj
        context['pagination'] = {
            'current_page': page_obj.number,
            'total_pages': paginator.num_pages,
            'has_previous': page_obj.has_previous(),
            'has_next': page_obj.has_next(),
            'previous_page_number': page_obj.previous_page_number() if page_obj.has_previous() else None,
            'next_page_number': page_obj.next_page_number() if page_obj.has_next() else None,
            'start_index': page_obj.start_index(),
            'end_index': page_obj.end_index(),
            'total_items': paginator.count,
            'page_range': list(paginator.page_range),
        }
        
        # Add search and filter context
        context['search_query'] = search_query
        context['status_filter'] = status_filter
        
        # Add status options for dropdown
        context['status_options'] = [
            {'value': 'all', 'text': 'All Transactions'},
            {'value': 'active', 'text': 'Active Transactions'},
            {'value': 'pending', 'text': 'Pending Invitations'},
            {'value': 'completed', 'text': 'Completed Transactions'},
        ]
        
        context['page_title'] = 'Transaction Dashboard'
        context['menu_active'] = 'investor_transactions'
        
        return context 