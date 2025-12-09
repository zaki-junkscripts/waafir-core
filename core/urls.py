# core/urls.py
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    auth,
    onboarding,
    twofactor,
    user_management,
    user_profile,
    investor_dashboard,
    oauth_handlers
)
from . import views
from .views import search_api, ai_artifacts, request_log_views
from .views.home import (
    root_redirect_view, dashboard_view, business_dashboard_view, 
    actual_dashboard_view, set_active_profile,
    accept_invitation, reject_invitation,
    get_invitation_notifications
)
from .views.dashboard_utils import get_filtered_users
from .views.password_reset import (
    CustomPasswordResetView, CustomPasswordResetDoneView,
    CustomPasswordResetConfirmView, CustomPasswordResetCompleteView
)
from .views.contact import ContactFormView
from .views.document_share import (
    ShareDocumentView, SharedWithMeView,
    AcceptInvitationView, RejectInvitationView
)
from .views.transaction_views import (
    TransactionViewSet, 
    TransactionDashboardView,
    TransactionDetailView,
    InvestorTransactionViewSet,
    InvestorTransactionDashboardView,
)
from .views.document_version_request_views import (
    request_document_version,
    approve_document_version_request,
    reject_document_version_request,
    upload_new_version_for_request,
)
from .views.onboarding_subscription import (
    onboarding_subscription,
    onboarding_create_checkout,
    onboarding_subscription_success,
    onboarding_skip_subscription
)
from .views.subscription import (
    subscription_management,
    create_checkout_session,
    create_portal_session,
    subscription_success,
    subscription_canceled,
    usage_details,
    plan_comparison,
    billing_history,
    fetch_invoices
)
from .views.stripe_webhook import stripe_webhook
from django.views.decorators.csrf import csrf_exempt, csrf_protect
from django.contrib.auth.decorators import login_required

# API Router
router = DefaultRouter()
router.register(r'transactions', TransactionViewSet, basename='transaction-api')
router.register(r'investor-transactions', InvestorTransactionViewSet, basename='investor-transaction-api')

# Create proper wrapper functions for InvestorTransactionViewSet
@login_required(login_url='login')
def investor_document_preview(request, pk, document_id):
    """
    Custom wrapper for the preview_document action of InvestorTransactionViewSet.
    This function creates a view that properly handles the request parameter.
    """
    # Create a function that will initialize the viewset with request
    def create_view(request, *args, **kwargs):
        # Instantiate the viewset with the request
        viewset = InvestorTransactionViewSet(request=request)
        # Configure the viewset
        viewset.format_kwarg = None
        viewset.args = args
        viewset.kwargs = kwargs
        # For the 'preview_document' action
        return viewset.preview_document(request, *args, **kwargs)
    
    # Return the view function with the current request, pk and document_id
    return create_view(request, pk=pk, document_id=document_id)

@login_required(login_url='login')
def investor_document_download(request, pk, document_id):
    """
    Custom wrapper for the download_document action of InvestorTransactionViewSet.
    This function creates a view that properly handles the request parameter.
    """
    # Create a function that will initialize the viewset with request
    def create_view(request, *args, **kwargs):
        # Instantiate the viewset with the request
        viewset = InvestorTransactionViewSet(request=request)
        # Configure the viewset
        viewset.format_kwarg = None
        viewset.args = args
        viewset.kwargs = kwargs
        # For the 'download_document' action
        return viewset.download_document(request, *args, **kwargs)
    
    # Return the view function with the current request, pk and document_id
    return create_view(request, pk=pk, document_id=document_id)

@login_required(login_url='login')
def investor_request_document_version(request, pk):
    """
    Custom wrapper for the request_document_version action of InvestorTransactionViewSet.
    This function creates a view that properly handles the request parameter.
    """
    # Create a function that will initialize the viewset with request
    def create_view(request, *args, **kwargs):
        # Instantiate the viewset with the request
        viewset = InvestorTransactionViewSet(request=request)
        # Configure the viewset
        viewset.format_kwarg = None
        viewset.args = args
        viewset.kwargs = kwargs
        # For the 'request_document_version' action
        return viewset.request_document_version(request, *args, **kwargs)
    
    # Return the view function with the current request and pk
    return create_view(request, pk=pk)

@login_required(login_url='login')
def investor_add_commitment(request, pk):
    """
    Custom wrapper for the add_commitment action of InvestorTransactionViewSet.
    This function creates a view that properly handles the request parameter.
    """
    # Create a function that will initialize the viewset with request
    def create_view(request, *args, **kwargs):
        # Instantiate the viewset with the request
        viewset = InvestorTransactionViewSet(request=request)
        # Configure the viewset
        viewset.format_kwarg = None
        viewset.args = args
        viewset.kwargs = kwargs
        # For the 'add_commitment' action
        if request.method == 'POST':
            return viewset.add_commitment(request, *args, **kwargs)
        # For GET requests, just return the form
        return viewset.retrieve(request, *args, **kwargs)
    
    # Return the view function with the current request and pk
    return create_view(request, pk=pk)

# Similarly, create wrapper functions for TransactionViewSet
@login_required(login_url='login')
def transaction_list(request):
    viewset = TransactionViewSet()
    viewset.request = request
    viewset.action = 'list'
    viewset.kwargs = {}
    viewset.format_kwarg = None
    
    # Use the proper DRF machinery to handle the rendering
    view = TransactionViewSet.as_view({'get': 'list'})
    return view(request)


@login_required(login_url='login')
def transaction_create(request):
    viewset = TransactionViewSet()
    viewset.request = request
    viewset.action = 'create'
    viewset.kwargs = {}
    viewset.format_kwarg = None
    
    # Use the proper DRF machinery to handle the rendering
    view = TransactionViewSet.as_view({'get': 'create', 'post': 'create'})
    return view(request)

@login_required(login_url='login')
def transaction_update(request, pk):
    viewset = TransactionViewSet()
    viewset.request = request
    viewset.action = 'update'
    viewset.kwargs = {'pk': pk}
    viewset.format_kwarg = None
    viewset.pk = pk
    
    # Use the proper DRF machinery to handle the rendering
    view = TransactionViewSet.as_view({'get': 'update', 'post': 'update'})
    return view(request, pk=pk)

@login_required(login_url='login')
def transaction_deactivate(request, pk):
    viewset = TransactionViewSet()
    viewset.request = request
    viewset.action = 'deactivate'
    viewset.kwargs = {'pk': pk}
    viewset.format_kwarg = None
    viewset.pk = pk
    
    # Use the proper DRF machinery to handle the rendering
    view = TransactionViewSet.as_view({'post': 'deactivate'})
    return view(request, pk=pk)

@login_required(login_url='login')
def transaction_activate(request, pk):
    viewset = TransactionViewSet()
    viewset.request = request
    viewset.action = 'activate'
    viewset.kwargs = {'pk': pk}
    viewset.format_kwarg = None
    viewset.pk = pk
    
    # Use the proper DRF machinery to handle the rendering
    view = TransactionViewSet.as_view({'post': 'activate'})
    return view(request, pk=pk)

@login_required(login_url='login')
def transaction_complete(request, pk):
    viewset = TransactionViewSet()
    viewset.request = request
    viewset.action = 'complete'
    viewset.kwargs = {'pk': pk}
    viewset.format_kwarg = None
    viewset.pk = pk
    
    # Use the proper DRF machinery to handle the rendering
    view = TransactionViewSet.as_view({'post': 'complete'})
    return view(request, pk=pk)

@login_required(login_url='login')
def transaction_add_documents(request, pk):
    viewset = TransactionViewSet()
    viewset.request = request
    viewset.action = 'add_documents'
    viewset.kwargs = {'pk': pk}
    viewset.format_kwarg = None
    viewset.pk = pk
    
    # Use the proper DRF machinery to handle the rendering
    view = TransactionViewSet.as_view({'post': 'add_documents'})
    return view(request, pk=pk)

@login_required(login_url='login')
def transaction_upload_documents(request, pk):
    viewset = TransactionViewSet()
    viewset.request = request
    viewset.action = 'upload_documents'
    viewset.kwargs = {'pk': pk}
    viewset.format_kwarg = None
    viewset.pk = pk
    
    # Use the proper DRF machinery to handle the rendering
    view = TransactionViewSet.as_view({'post': 'upload_documents'})
    return view(request, pk=pk)

@login_required(login_url='login')
def transaction_remove_document(request, pk, doc_id):
    viewset = TransactionViewSet()
    viewset.request = request
    viewset.action = 'remove_document'
    viewset.kwargs = {'pk': pk, 'doc_id': doc_id}
    viewset.format_kwarg = None
    viewset.pk = pk
    
    # Use the proper DRF machinery to handle the rendering
    view = TransactionViewSet.as_view({'post': 'remove_document'})
    return view(request, pk=pk, doc_id=doc_id)

@login_required(login_url='login')
def transaction_preview_document(request, pk, document_id):
    viewset = TransactionViewSet()
    viewset.request = request
    viewset.action = 'preview_document'
    viewset.kwargs = {'pk': pk, 'document_id': document_id}
    viewset.format_kwarg = None
    viewset.pk = pk
    
    # Use the proper DRF machinery to handle the rendering
    view = TransactionViewSet.as_view({'get': 'preview_document'})
    return view(request, pk=pk, document_id=document_id)

@login_required(login_url='login')
def transaction_search_investors(request, pk):
    viewset = TransactionViewSet()
    viewset.request = request
    viewset.action = 'search_investors'
    viewset.kwargs = {'pk': pk}
    viewset.format_kwarg = None
    viewset.pk = pk
    
    # Use the proper DRF machinery to handle the rendering
    view = TransactionViewSet.as_view({'get': 'search_investors'})
    return view(request, pk=pk)

@login_required(login_url='login')
def transaction_invite_investors(request, pk):
    viewset = TransactionViewSet()
    viewset.request = request
    viewset.action = 'invite_investors'
    viewset.kwargs = {'pk': pk}
    viewset.format_kwarg = None
    viewset.pk = pk
    
    # Use the proper DRF machinery to handle the rendering
    view = TransactionViewSet.as_view({'get': 'invite_investors', 'post': 'invite_investors'})
    return view(request, pk=pk)

@login_required(login_url='login')
def transaction_resend_invitation(request, pk, access_id):
    viewset = TransactionViewSet()
    viewset.request = request
    viewset.action = 'resend_invitation'
    viewset.kwargs = {'pk': pk, 'access_id': access_id}
    viewset.format_kwarg = None
    viewset.pk = pk
    
    # Use the proper DRF machinery to handle the rendering
    view = TransactionViewSet.as_view({'post': 'resend_invitation'})
    return view(request, pk=pk, access_id=access_id)

@login_required(login_url='login')
def transaction_revoke_access(request, pk, access_id):
    viewset = TransactionViewSet()
    viewset.request = request
    viewset.action = 'revoke_access'
    viewset.kwargs = {'pk': pk, 'access_id': access_id}
    viewset.format_kwarg = None
    viewset.pk = pk
    
    # Use the proper DRF machinery to handle the rendering
    view = TransactionViewSet.as_view({'post': 'revoke_access'})
    return view(request, pk=pk, access_id=access_id)

@login_required(login_url='login')
def transaction_get_investors(request, pk):
    viewset = TransactionViewSet()
    viewset.request = request
    viewset.action = 'get_investors'
    viewset.kwargs = {'pk': pk}
    viewset.format_kwarg = None
    viewset.pk = pk
    
    # Use the proper DRF machinery to handle the rendering
    view = TransactionViewSet.as_view({'get': 'get_investors'})
    return view(request, pk=pk)

urlpatterns = [
    # Organization management
    path('', root_redirect_view, name='root'),
    path('home/', dashboard_view, name='home'),
    path('dashboard/', actual_dashboard_view, name='dashboard'),
    # path('old-dashboard/', actual_dashboard_view, name='old_dashboard'),  # Keep old dashboard accessible for testing
    path('api/test-material/users/', get_filtered_users, name='get_filtered_users'),
    path('api/dashboard/users/', get_filtered_users, name='get_dashboard_users'),
    path('business-dashboard/<uuid:profile_id>/', business_dashboard_view, name='business_dashboard'),
    path('set-active-profile/<uuid:profile_id>/', set_active_profile, name='set_active_profile'),
    path('accept-invitation/<uuid:invitation_id>/', accept_invitation, name='accept_invitation'),
    path('reject-invitation/<uuid:invitation_id>/', reject_invitation, name='reject_invitation'),
    path('invitations/count/', get_invitation_notifications, name='get_invitation_notifications'),
    
    # Authentication URLs
    path('login/', auth.login_view, name='login'),
    path('logout/', auth.logout_view, name='logout'),
    path('register/', auth.register_view, name='register'),
    
    # OAuth error handler
    path('oauth/error/', oauth_handlers.oauth_error_handler, name='oauth_error'),

    # RAG Search proxy
    path('search/', search_api.search, name='search'),
    path('search', search_api.search),

    # AI artifacts
    path('api/documents/<uuid:document_id>/translate/', ai_artifacts.translate_document, name='document_translate'),
    
    # Onboarding URLs
    path('onboarding/company-choice/', onboarding.company_choice_view, name='company_choice'),
    path('onboarding/join-company/', onboarding.join_company_view, name='join_company'),
    path('onboarding/step-1/', onboarding.onboarding_step_one, name='onboarding_step_one'),
    path('onboarding/step-2/', onboarding.onboarding_step_two, name='onboarding_step_two'),
    path('onboarding/subscription/', onboarding_subscription, name='onboarding_subscription'),
    path('onboarding/subscription/create-checkout/', onboarding_create_checkout, name='onboarding_create_checkout'),
    path('onboarding/subscription/success/', onboarding_subscription_success, name='onboarding_subscription_success'),
    path('onboarding/subscription/skip/', onboarding_skip_subscription, name='onboarding_skip_subscription'),
    path('onboarding/step-3/', onboarding.onboarding_step_three, name='onboarding_step_three'),
    path('onboarding/api/get-presigned-url/', views.get_presigned_url, name='get_presigned_url'),
    
    # Profile management URLs
    path('profile/', user_management.profile_view, name='profile_view'),
    path('profile/update/', user_management.update_profile, name='update_profile'),
    path('profile/update/business/', user_management.update_business_profile, name='update_business_profile'),
    path('profile/update/kyc/', user_management.update_kyc, name='update_kyc'),
    
    # User Profile URLs (personal info)
    path('user-profile/', user_profile.user_profile_view, name='user_profile_view'),
    path('user-profile/update/', user_profile.update_user_profile, name='update_user_profile'),
    path('user-profile/delete-picture/', user_profile.delete_profile_picture, name='delete_profile_picture'),
    
    # Password reset URLs
    path('password-reset/', CustomPasswordResetView.as_view(), name='password_reset'),
    path('password-reset/done/', 
         CustomPasswordResetDoneView.as_view(), 
         name='password_reset_done'),
    path('password-reset-confirm/<uidb64>/<token>/',
         CustomPasswordResetConfirmView.as_view(),
         name='password_reset_confirm'),
    path('password-reset-complete/',
         CustomPasswordResetCompleteView.as_view(),
         name='password_reset_complete'),
    
    # Two-factor authentication
    path('2fa/', twofactor.two_factor_verification, name='two_factor_verification'),
    path('2fa/resend/', twofactor.resend_otp, name='resend_otp'),
    
    # API endpoints
    path('api/documents/<uuid:document_id>/share/', ShareDocumentView.as_view(), name='api_share_document'),
    
    # User Management URLs
    path('users/', user_management.user_list, name='user_list'),
    path('users/invite/', user_management.invite_user, name='invite_user'),
    path('users/cancel-invitation/<uuid:invitation_id>/', user_management.cancel_invitation, name='cancel_invitation'),
    path('users/update-role/<int:user_id>/', user_management.update_user_role, name='update_user_role'),
    path('users/deactivate/<int:user_id>/', user_management.deactivate_user, name='deactivate_user'),
    path('users/resend-invitation/<uuid:invitation_id>/', user_management.resend_invitation, name='resend_invitation'),
    
    # API router
    path('api/', include(router.urls)),
    path('api/contact/', ContactFormView.as_view(), name='api_contact_form'),
    
    # Dataroom URLs
    path('dataroom/', include([
        path('', views.dataroom_view, name='dataroom'),
        path('shared-with-me/', SharedWithMeView.as_view(), name='shared_with_me'),
        path('archived/', views.archived_files_view, name='archived_files'),
        path('folders/<uuid:folder_id>/', views.folder_view, name='folder_view'),
        path('document/upload/', views.upload_document, name='upload_document'),
        path('document/update-transactions/', views.update_transactions, name='update_transactions'),
        path('folder/create/', views.create_folder, name='create_folder'),
        path('document/<uuid:document_id>/download/<str:version>/', views.download_document, name='download_document'),
        path('document/<uuid:document_id>/download/', views.download_document, name='download_document_latest'),
        path('document/<uuid:document_id>/delete/', views.delete_item, name='delete_item'),
        path('document/<uuid:document_id>/permanently-delete/', views.permanently_delete_empty_folder, name='permanently_delete_empty_folder'),
        path('document/<uuid:document_id>/unarchive/', views.unarchive_item, name='unarchive_item'),
        path('document/<uuid:document_id>/', views.document_preview, name='document_preview'),
        path('document/<uuid:document_id>/preview/', views.document_preview, name='document_preview_with_suffix'),
        path('document/<uuid:document_id>/view/', views.view_document, name='view_document'),
        path('document/<uuid:document_id>/details/', views.get_document_details, name='get_document_details'),
        path('document/<uuid:document_id>/versions/', views.get_versions, name='get_document_versions'),
        path('document/<uuid:document_id>/get-file-securely/', views.get_file_securely, name='get_file_securely'),
        path('document/<uuid:document_id>/upload-version/', views.upload_new_version, name='upload_new_version'),
        path('version/<uuid:version_id>/download/', views.download_version, name='download_version'),
        path('version/<uuid:version_id>/unarchive/', views.unarchive_version, name='unarchive_version'),
        path('document/<uuid:document_id>/accept-invitation/', AcceptInvitationView.as_view(), name='document_accept_invitation'),
        path('document/<uuid:document_id>/reject-invitation/', RejectInvitationView.as_view(), name='document_reject_invitation'),
        path('document/<uuid:document_id>/revoke-access/<uuid:user_id>/', views.revoke_access, name='revoke_access'),
        path('document/<uuid:document_id>/update-access/', views.update_access_permissions, name='update_access_permissions'),
        path('search/', views.search_documents, name='search_documents'),
        path('search-archived/', views.search_archived_documents, name='search_archived_documents'),
        path('document/<uuid:document_id>/move/', views.move_document, name='move_document'),
        path('folder/<uuid:folder_id>/move/', views.move_folder, name='move_folder'),
        path('document/<uuid:document_id>/rename/', views.rename_item, name='rename_item'),
        path('document/<uuid:document_id>/toggle-encryption/', views.toggle_encryption, name='toggle_encryption'),
        path('document/<uuid:document_id>/toggle-watermark/', views.toggle_watermark, name='toggle_watermark'),
        path('document/<uuid:document_id>/toggle-favorite/', views.toggle_favorite, name='toggle_favorite'),
        path('favorites/', views.get_favorites, name='get_favorites'),
        path('favorites/view/', views.favorites_view, name='favorites_view'),
        path('media/watermarked/<str:filename>', views.serve_pdf, name='serve_pdf'),
        path('bulk-archive/', views.dataroom.bulk_archive, name='bulk_archive'),
        path('bulk-toggle-favorite/', views.dataroom.bulk_toggle_favorite, name='bulk_toggle_favorite'),
        path('ai/suggest-structure/', views.suggest_dataroom_structure, name='ai_suggest_structure'),
        path('ai/export/', views.export_structure_report, name='ai_export_structure'),
        path('ai/create-transaction/', views.create_transaction_from_ai_organize, name='ai_create_transaction'),
    ])),
    
    # Transaction URLs (HTML pages)
    path('transactions/', TransactionDashboardView.as_view(), name='transaction-dashboard'),
    path('transactions/detail/<int:pk>/', TransactionDetailView.as_view(), name='transaction-detail'),
    path('transactions/list/', transaction_list, name='transaction-list'),
    path('transactions/create/', transaction_create, name='transaction-create'),
    path('transactions/<int:pk>/edit/', transaction_update, name='transaction-edit'),
    path('transactions/<int:pk>/deactivate/', transaction_deactivate, name='transaction-deactivate'),
    path('transactions/<int:pk>/activate/', transaction_activate, name='transaction-activate'),
    path('transactions/<int:pk>/complete/', transaction_complete, name='transaction-complete'),
    path('transactions/<int:pk>/add-documents/', transaction_add_documents, name='transaction-add-documents'),
    path('transactions/<int:pk>/upload-documents/', transaction_upload_documents, name='transaction-upload-documents'),
    path('transactions/<int:pk>/remove-document/<str:doc_id>/', transaction_remove_document, name='transaction-remove-document'),
    path('transactions/<int:pk>/document/<uuid:document_id>/preview/', transaction_preview_document, name='transaction-document-preview'),
    path('transactions/<int:pk>/search_investors/', transaction_search_investors, name='transaction-search-investors'),
    path('transactions/<int:pk>/invite_investors/', transaction_invite_investors, name='transaction-invite-investors'),
    path('transactions/<int:pk>/investors/', transaction_get_investors, name='transaction-get-investors'),
    path('transactions/<int:pk>/resend-invitation/<int:access_id>/', transaction_resend_invitation, name='transaction-resend-invitation'),
    path('transactions/<int:pk>/revoke-access/<int:access_id>/', transaction_revoke_access, name='transaction-revoke-access'),
    
    # Permission Management URLs
    path('transactions/<int:pk>/permissions/investors/', 
         TransactionViewSet.as_view({'get': 'get_investor_permissions'}), 
         name='transaction-investors-permissions'),
    path('transactions/<int:pk>/permissions/set/', 
         TransactionViewSet.as_view({'post': 'set_permissions'}), 
         name='transaction-set-permissions'),
    path('transactions/<int:pk>/permissions/document/<uuid:document_id>/', 
         TransactionViewSet.as_view({'get': 'get_document_permissions'}), 
         name='transaction-document-permissions'),
    path('transactions/<int:pk>/permissions/folder/', 
         TransactionViewSet.as_view({'get': 'get_folder_permissions'}), 
         name='transaction-folder-permissions'),
    path('transactions/<int:pk>/permissions/folder/<uuid:folder_id>/child-count/',
        TransactionViewSet.as_view({'get': 'get_folder_child_count'}),
        name='transaction-folder-child-count'),
    path('transactions/<int:pk>/permissions/bulk-set/', 
         TransactionViewSet.as_view({'post': 'set_bulk_permissions'}), 
         name='transaction-bulk-set-permissions'),
    
    # Transaction Commitments
    path('transactions/<int:pk>/commitments/', 
         TransactionViewSet.as_view({'get': 'get_commitments'}), 
         name='transaction-commitments'),

    # Investor Transaction URLs (HTML pages)
    path('investor/transactions/', InvestorTransactionDashboardView.as_view(), name='investor-transaction-dashboard'),
    
    # Fix the problematic URL pattern - Use the dedicated function-based view
    path('investor/transactions/list/', investor_dashboard.investor_transaction_list, name='investor-transaction-list'),
    
    # SECURITY FIX: Use the secure function-based view directly
    path('investor/transactions/<int:pk>/', 
         investor_dashboard.investor_transaction_detail, 
         name='investor-transaction-detail'),
    
    # Explicitly define as a separate route for clarity - add "accept-invitation" action to improve debugging
    path('investor/transactions/<int:pk>/accept-invitation/', 
         investor_dashboard.investor_accept_invitation, 
         name='investor-transaction-accept'),
         
    path('investor/transactions/<int:pk>/document/<uuid:document_id>/preview/', 
         csrf_protect(investor_document_preview), 
         name='investor-transaction-document-preview'),

    path('investor/transactions/<int:pk>/document/<uuid:document_id>/download/', 
         investor_document_download, 
         name='investor-transaction-document-download'),

    path('investor/transactions/<int:pk>/request-document-version/', 
         request_document_version, 
         name='investor-request-document-version'),

    path('investor/transactions/<int:pk>/add-commitment/', 
         investor_add_commitment, 
         name='investor-add-commitment'),
    
    # Investor Startup Dashboard URLs
    path('investor/startups/', investor_dashboard.InvestorStartupDashboardView.as_view(), name='investor-startups'),
    path('investor/startups/<uuid:pk>/', investor_dashboard.StartupPerformanceDashboardView.as_view(), name='investor-startup-performance'),
    
    # Document Version Request URLs
    path('api/document-version-requests/', request_document_version, name='create_document_version_request'),
    path('api/document-version-requests/<uuid:request_id>/approve/', approve_document_version_request, name='approve_document_version_request'),
    path('api/document-version-requests/<uuid:request_id>/reject/', reject_document_version_request, name='reject_document_version_request'),
    path('api/document-version-requests/<uuid:request_id>/upload/', upload_new_version_for_request, name='upload_version_for_request'),
    
    # Subscription URLs
    path('subscription/', subscription_management, name='subscription_management'),
    path('subscription/create-checkout/', create_checkout_session, name='create_checkout_session'),
    path('subscription/create-portal/', create_portal_session, name='create_portal_session'),
    path('subscription/success/', subscription_success, name='subscription_success'),
    path('subscription/canceled/', subscription_canceled, name='subscription_canceled'),
    path('subscription/usage/', usage_details, name='subscription_usage'),
    path('subscription/plans/', plan_comparison, name='subscription_plans'),
    path('subscription/billing/', billing_history, name='subscription_billing'),
    path('subscription/api/invoices/', fetch_invoices, name='fetch_invoices'),
    # Webhook endpoints (support both with and without trailing slash to avoid redirects on POST)
    path('api/stripe/webhook/', stripe_webhook, name='stripe_webhook'),
    path('api/stripe/webhook', stripe_webhook, name='stripe_webhook_no_slash'),

    # Observability & diagnostics
    path('internal/logs/', request_log_views.RequestLogFeedView.as_view(), name='request-log-feed'),

    # Transaction management routes
    path('transactions/', TransactionDashboardView.as_view(), name='transaction-dashboard'),
    path('transactions/create/', TransactionViewSet.as_view({'get': 'create', 'post': 'create'}), name='transaction-create'),
    path('transactions/detail/<int:pk>/', TransactionDetailView.as_view(), name='transaction-detail'),
    path('transactions/update/<int:pk>/', TransactionViewSet.as_view({'get': 'update', 'post': 'update'}), name='transaction-update'),
    path('transactions/api/<int:pk>/', TransactionViewSet.as_view({'get': 'retrieve'}), name='transaction-api-detail'),
    path('transactions/activate/<int:pk>/', TransactionViewSet.as_view({'post': 'activate'}), name='transaction-activate'),
    path('transactions/deactivate/<int:pk>/', TransactionViewSet.as_view({'post': 'deactivate'}), name='transaction-deactivate'),
    path('transactions/<int:pk>/version-requests/', TransactionViewSet.as_view({'get': 'get_version_requests'}), name='transaction_version_requests_api'),
    path('dataroom/storage-info/', views.get_storage_info, name='dataroom_storage_info'),

]