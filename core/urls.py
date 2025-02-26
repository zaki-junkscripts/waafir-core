# core/urls.py
from django.urls import path
from .views import (
    auth,
    onboarding,
    twofactor,
    password_reset,
    dataroom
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
    
    # Dataroom URLs
    path('dataroom/', dataroom.dataroom_view, name='dataroom'),
    path('dataroom/favorites/', dataroom.favorites_view, name='favorites'),
    path('dataroom/shared/', SharedWithMeView.as_view(), name='shared_documents'),
    path('dataroom/create-folder/', dataroom.create_folder, name='create_folder'),
    path('dataroom/upload/', dataroom.upload_document, name='upload_document'),
    path('dataroom/document/<uuid:document_id>/versions/', dataroom.get_versions, name='get_versions'),
    path('dataroom/document/<uuid:document_id>/upload-version/', dataroom.upload_new_version, name='upload_new_version'),
    path('dataroom/document/<uuid:document_id>/download/', dataroom.download_document, name='download_document'),
    path('dataroom/document/<uuid:document_id>/details/', dataroom.get_document_details, name='get_document_details'),
    path('dataroom/document/<uuid:document_id>/toggle-favorite/', dataroom.toggle_favorite, name='toggle_favorite'),
    path('dataroom/version/<uuid:version_id>/download/', dataroom.download_version, name='download_version'),
    path('dataroom/delete/<uuid:item_id>/', dataroom.delete_item, name='delete_item'),
    
    # Document sharing URLs
    path('api/documents/<uuid:document_id>/share/', ShareDocumentView.as_view(), name='share_document'),
    path('api/documents/shared-with-me/', SharedWithMeView.as_view(), name='shared_with_me'),
    path('api/documents/<uuid:document_id>/accept-invitation/', AcceptInvitationView.as_view(), name='accept_invitation'),
    path('api/documents/<uuid:document_id>/reject-invitation/', RejectInvitationView.as_view(), name='reject_invitation'),
    
    # Company joining URLs
    path('company/join-with-nda/', onboarding.join_company_with_nda, name='join_company_with_nda'),
]