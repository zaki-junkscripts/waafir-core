# core/urls.py
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    auth,
    onboarding,
    twofactor,
    password_reset,
    dataroom,
    user_management,
    user_profile,
    investor_dashboard
)
from .views.home import (
    dashboard_view, business_dashboard_view, 
    actual_dashboard_view, set_active_profile,
    accept_invitation, reject_invitation,
    get_invitation_notifications
)
from .views.password_reset import (
    CustomPasswordResetView, CustomPasswordResetDoneView,
    CustomPasswordResetConfirmView, CustomPasswordResetCompleteView
)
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
from . import views

# API Router
router = DefaultRouter()
router.register(r'transactions', TransactionViewSet, basename='transaction-api')
router.register(r'investor-transactions', InvestorTransactionViewSet, basename='investor-transaction-api')

urlpatterns = [
    # Organization management
    path('', dashboard_view, name='home'),
    path('dashboard/', actual_dashboard_view, name='dashboard'),
    path('business-dashboard/<uuid:profile_id>/', business_dashboard_view, name='business_dashboard'),
    path('set-active-profile/<uuid:profile_id>/', set_active_profile, name='set_active_profile'),
    path('accept-invitation/<uuid:invitation_id>/', accept_invitation, name='accept_invitation'),
    path('reject-invitation/<uuid:invitation_id>/', reject_invitation, name='reject_invitation'),
    path('invitations/count/', get_invitation_notifications, name='get_invitation_notifications'),
    
    # Authentication URLs
    path('login/', auth.login_view, name='login'),
    path('logout/', auth.logout_view, name='logout'),
    path('register/', auth.register_view, name='register'),
    
    # Onboarding URLs
    path('onboarding/company-choice/', onboarding.company_choice_view, name='company_choice'),
    path('onboarding/join-company/', onboarding.join_company_view, name='join_company'),
    path('onboarding/step-1/', onboarding.onboarding_step_one, name='onboarding_step_one'),
    path('onboarding/step-2/', onboarding.onboarding_step_two, name='onboarding_step_two'),
    path('onboarding/step-3/', onboarding.onboarding_step_three, name='onboarding_step_three'),
    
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
    
    # Dataroom URLs - Comment out problematic views until they're implemented
    path('dataroom/', dataroom.dataroom_view, name='dataroom'),
    path('dataroom/shared-with-me/', SharedWithMeView.as_view(), name='shared_with_me'),
    path('dataroom/archived/', dataroom.archived_files_view, name='archived_files'),
    # Temporarily commenting out URLs with non-existent view functions
    # path('dataroom/folder/<uuid:folder_id>/', dataroom.folder_view, name='folder_view'),
    path('dataroom/document/upload/', dataroom.upload_document, name='upload_document'),
    path('dataroom/document/update-transactions/', dataroom.update_transactions, name='update_transactions'),
    path('dataroom/folder/create/', dataroom.create_folder, name='create_folder'),
    # path('dataroom/document/create/', dataroom.create_document, name='create_document'),
    path('dataroom/document/<uuid:document_id>/download/', dataroom.download_document, name='download_document'),
    path('dataroom/document/<uuid:document_id>/delete/', dataroom.delete_item, name='delete_item'),
    path('dataroom/document/<uuid:document_id>/unarchive/', dataroom.unarchive_item, name='unarchive_item'),
    # path('dataroom/folder/<uuid:folder_id>/delete/', dataroom.delete_folder, name='delete_folder'),
    path('dataroom/document/<uuid:document_id>/', dataroom.document_preview, name='document_preview'),
    path('dataroom/document/<uuid:document_id>/preview/', dataroom.document_preview, name='document_preview_with_suffix'),
    path('dataroom/document/<uuid:document_id>/view/', dataroom.view_document, name='view_document'),
    path('dataroom/document/<uuid:document_id>/details/', dataroom.get_document_details, name='get_document_details'),
    path('dataroom/document/<uuid:document_id>/versions/', dataroom.get_versions, name='get_document_versions'),
    path('dataroom/document/<uuid:document_id>/upload-version/', dataroom.upload_new_version, name='upload_new_version'),
    path('dataroom/version/<uuid:version_id>/download/', dataroom.download_version, name='download_version'),
    path('dataroom/version/<uuid:version_id>/unarchive/', dataroom.unarchive_version, name='unarchive_version'),
    
    # Legacy document invitation paths (to be updated)
    path('dataroom/document/<uuid:document_id>/accept-invitation/', AcceptInvitationView.as_view(), name='document_accept_invitation'),
    path('dataroom/document/<uuid:document_id>/reject-invitation/', RejectInvitationView.as_view(), name='document_reject_invitation'),
    path('dataroom/document/<uuid:document_id>/revoke-access/<uuid:user_id>/', dataroom.revoke_access, name='revoke_access'),
    path('dataroom/document/<uuid:document_id>/update-access/', dataroom.update_access_permissions, name='update_access_permissions'),
    path('dataroom/search/', dataroom.search_documents, name='search_documents'),
    path('dataroom/document/<uuid:document_id>/move/', dataroom.move_document, name='move_document'),
    path('dataroom/folder/<uuid:folder_id>/move/', dataroom.move_folder, name='move_folder'),
    path('dataroom/document/<uuid:document_id>/rename/', dataroom.rename_item, name='rename_item'),
    path('dataroom/document/<uuid:document_id>/toggle-encryption/', dataroom.toggle_encryption, name='toggle_encryption'),
    path('dataroom/document/<uuid:document_id>/toggle-watermark/', dataroom.toggle_watermark, name='toggle_watermark'),
    path('dataroom/document/<uuid:document_id>/toggle-favorite/', dataroom.toggle_favorite, name='toggle_favorite'),
    path('dataroom/favorites/', dataroom.get_favorites, name='get_favorites'),
    path('dataroom/favorites/view/', dataroom.favorites_view, name='favorites_view'),
    path('dataroom/media/watermarked/<str:filename>', dataroom.serve_pdf, name='serve_pdf'),
    
    # Transaction URLs (HTML pages)
    path('transactions/', TransactionDashboardView.as_view(), name='transaction-dashboard'),
    path('transactions/list/', TransactionViewSet.as_view({'get': 'list'}), name='transaction-list'),
    path('transactions/<int:pk>/', TransactionDetailView.as_view(), name='transaction-detail'),
    path('transactions/create/', TransactionViewSet.as_view({'get': 'create', 'post': 'create'}), name='transaction-create'),
    path('transactions/<int:pk>/edit/', TransactionViewSet.as_view({'get': 'update', 'post': 'update'}), name='transaction-edit'),
    path('transactions/<int:pk>/deactivate/', TransactionViewSet.as_view({'post': 'deactivate'}), name='transaction-deactivate'),
    path('transactions/<int:pk>/activate/', TransactionViewSet.as_view({'post': 'activate'}), name='transaction-activate'),
    path('transactions/<int:pk>/add-documents/', TransactionViewSet.as_view({'post': 'add_documents'}), name='transaction-add-documents'),
    path('transactions/<int:pk>/upload-documents/', TransactionViewSet.as_view({'post': 'upload_documents'}), name='transaction-upload-documents'),
    path('transactions/<int:pk>/remove-document/<str:doc_id>/', TransactionViewSet.as_view({'post': 'remove_document'}), name='transaction-remove-document'),
    path('transactions/<int:pk>/document/<uuid:document_id>/preview/', TransactionViewSet.as_view({'get': 'preview_document'}), name='transaction-document-preview'),
    path('transactions/<int:pk>/search_investors/', TransactionViewSet.as_view({'get': 'search_investors'}), name='transaction-search-investors'),
    path('transactions/<int:pk>/invite_investors/', TransactionViewSet.as_view({'post': 'invite_investors'}), name='transaction-invite-investors'),
    path('dataroom/document/<uuid:document_id>/excel-data/', dataroom.excel_data, name='excel_data'),
    path('transactions/<int:pk>/resend-invitation/<int:access_id>/', TransactionViewSet.as_view({'post': 'resend_invitation'}), name='transaction-resend-invitation'),
    path('transactions/<int:pk>/revoke-access/<int:access_id>/', TransactionViewSet.as_view({'post': 'revoke_access'}), name='transaction-revoke-access'),
    
    # Investor Transaction URLs (HTML pages)
    path('investor/transactions/', InvestorTransactionDashboardView.as_view(), name='investor-transaction-dashboard'),
    path('investor/transactions/list/', InvestorTransactionViewSet.as_view({'get': 'list'}), name='investor-transaction-list'),
    path('investor/transactions/<int:pk>/', InvestorTransactionViewSet.as_view({'get': 'retrieve'}), name='investor-transaction-detail'),
    path('investor/transactions/<int:pk>/accept-invitation/', InvestorTransactionViewSet.as_view({'post': 'accept_invitation'}), name='investor-transaction-accept'),
    path('investor/transactions/<int:pk>/document/<uuid:document_id>/preview/', InvestorTransactionViewSet.as_view({'get': 'preview_document'}), name='investor-transaction-document-preview'),
    path('investor/transactions/<int:pk>/document/<uuid:document_id>/download/', InvestorTransactionViewSet.as_view({'post': 'download_document'}), name='investor-transaction-document-download'),
    path('investor/transactions/<int:pk>/request-document-version/', InvestorTransactionViewSet.as_view({'post': 'request_document_version'}), name='investor-request-document-version'),
    path('investor/transactions/<int:pk>/add-commitment/', InvestorTransactionViewSet.as_view({'post': 'add_commitment'}), name='investor-add-commitment'),
    
    # Investor Startup Dashboard URLs
    path('investor/startups/', investor_dashboard.InvestorStartupDashboardView.as_view(), name='investor-startups'),
    path('investor/startups/<uuid:pk>/', investor_dashboard.StartupPerformanceDashboardView.as_view(), name='investor-startup-performance'),
]