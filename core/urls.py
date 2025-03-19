# core/urls.py
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    auth,
    onboarding,
    twofactor,
    password_reset,
    dataroom,
    user_management
)
from .views.home import dashboard_view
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
)
from . import views

# API Router
router = DefaultRouter()
router.register(r'transactions', TransactionViewSet, basename='transaction-api')

urlpatterns = [
    path('', dashboard_view, name='home'),
    path('login/', auth.login_view, name='login'),
    path('logout/', auth.logout_view, name='logout'),
    path('register/', auth.register_view, name='register'),
    
    # Onboarding URLs
    path('onboarding/company-choice/', onboarding.company_choice_view, name='company_choice'),
    path('onboarding/join-company/', onboarding.join_company_view, name='join_company'),
    path('onboarding/step-1/', onboarding.onboarding_step_one, name='onboarding_step_one'),
    path('onboarding/step-2/', onboarding.onboarding_step_two, name='onboarding_step_two'),
    path('onboarding/step-3/', onboarding.onboarding_step_three, name='onboarding_step_three'),
    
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
    
    # Dataroom URLs
    path('dataroom/', dataroom.dataroom_view, name='dataroom'),
    path('dataroom/favorites/', dataroom.favorites_view, name='favorites'),
    path('dataroom/shared/', SharedWithMeView.as_view(), name='shared_documents'),
    path('dataroom/security/', dataroom.security_settings_view, name='dataroom_security'),
    path('dataroom/document/<uuid:document_id>/preview/', dataroom.document_preview, name='document_preview'),
    path('dataroom/create-folder/', dataroom.create_folder, name='create_folder'),
    path('dataroom/upload/', dataroom.upload_document, name='upload_document'),
    path('dataroom/document/<uuid:document_id>/versions/', dataroom.get_versions, name='get_versions'),
    path('dataroom/document/<uuid:document_id>/upload-version/', dataroom.upload_new_version, name='upload_new_version'),
    path('dataroom/document/<uuid:document_id>/download/', dataroom.download_document, name='download_document'),
    path('dataroom/document/<uuid:document_id>/details/', dataroom.get_document_details, name='get_document_details'),
    path('dataroom/document/<uuid:document_id>/toggle-favorite/', dataroom.toggle_favorite, name='toggle_favorite'),
    path('dataroom/document/<uuid:document_id>/view/', dataroom.view_document, name='view_document'),
    path('dataroom/document/<uuid:document_id>/check-print-permission/', dataroom.check_print_permission, name='check_print_permission'),
    path('dataroom/version/<uuid:version_id>/download/', dataroom.download_version, name='download_version'),
    path('dataroom/delete/<uuid:item_id>/', dataroom.delete_item, name='delete_item'),
    
    # New dataroom routes
    path('dataroom/document/<uuid:document_id>/share/', dataroom.share_document, name='share_document'),
    path('dataroom/document/<uuid:document_id>/accept-invitation/', AcceptInvitationView.as_view(), name='accept_invitation'),
    path('dataroom/document/<uuid:document_id>/reject-invitation/', RejectInvitationView.as_view(), name='reject_invitation'),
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
    path('media/watermarked/<str:filename>', dataroom.serve_pdf, name='serve_pdf'),
    
    # Transaction URLs (HTML pages)
    path('transactions/', TransactionDashboardView.as_view(), name='transaction-dashboard'),
    path('transactions/list/', TransactionViewSet.as_view({'get': 'list'}), name='transaction-list'),
    path('transactions/<int:pk>/', TransactionDetailView.as_view(), name='transaction-detail'),
    path('transactions/create/', TransactionViewSet.as_view({'get': 'create', 'post': 'create'}), name='transaction-create'),
    path('transactions/<int:pk>/edit/', TransactionViewSet.as_view({'get': 'update', 'post': 'update'}), name='transaction-edit'),
    path('transactions/<int:pk>/activate/', TransactionViewSet.as_view({'post': 'activate'}), name='transaction-activate'),
    path('transactions/<int:pk>/deactivate/', TransactionViewSet.as_view({'post': 'deactivate'}), name='transaction-deactivate'),
    path('transactions/<int:pk>/add-documents/', TransactionViewSet.as_view({'post': 'add_documents'}), name='transaction-add-documents'),
    path('transactions/<int:pk>/resend-invitation/<int:access_id>/', TransactionViewSet.as_view({'post': 'resend_invitation'}), name='transaction-resend-invitation'),
    
    # API endpoints
    path('api/v1/', include(router.urls)),  # Changed from api/ to api/v1/
]