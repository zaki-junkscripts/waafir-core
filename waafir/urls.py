"""
URL configuration for waafir project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.contrib import admin
from django.urls import path, include, re_path
from django.conf import settings
from django.conf.urls.static import static
from core.views.admin_auth import admin_login, admin_2fa
from core.views.twofactor import resend_otp
from core.views.password_reset import (
    CustomPasswordResetView, CustomPasswordResetDoneView,
    CustomPasswordResetConfirmView, CustomPasswordResetCompleteView
)
from core.admin_views import admin_dashboard, performance_data_upload_view, performance_data_status  # Import our custom dashboard view
from core.views import ai_sandbox  # AI Prompt Sandbox views
from django.views.defaults import page_not_found, server_error
from core.views.error_views import custom_404_view
from core.views.health import health_check

# Override the default admin login URL to prevent conflicts
admin.site.site_url = '/'  # Set a default site_url to point to homepage

urlpatterns = [
    # Health check endpoint for ALB (without trailing slash to match ALB config)
    path("health", health_check, name="health_check"),
    # Admin login URLs must come before admin URLs
    path("admin/login/", admin_login, name="admin_login"),
    path("admin/2fa/", admin_2fa, name="admin_2fa"),
    path("admin/2fa/resend/", resend_otp, name="admin_2fa_resend"),
    
    # Admin password reset URLs
    path('admin/password-reset/', 
         CustomPasswordResetView.as_view(template_name='admin/password_reset.html'), 
         name='admin_password_reset'),
    path('admin/password-reset/done/', 
         CustomPasswordResetDoneView.as_view(template_name='admin/password_reset_done.html'), 
         name='admin_password_reset_done'),
    path('admin/password-reset-confirm/<uidb64>/<token>/',
         CustomPasswordResetConfirmView.as_view(template_name='admin/password_reset_confirm.html'),
         name='admin_password_reset_confirm'),
    path('admin/password-reset-complete/',
         CustomPasswordResetCompleteView.as_view(template_name='admin/password_reset_complete.html'),
         name='admin_password_reset_complete'),
    
    # Custom admin dashboard - must come before admin.site.urls
    path("admin/dashboard/", admin_dashboard, name="admin_dashboard"),
    
    # Admin historical upload - must come before admin.site.urls
    path("admin/performance-data/<uuid:business_profile_id>/", performance_data_upload_view, name="admin_performance_data"),
    path("admin/performance-data/<uuid:business_profile_id>/status/", performance_data_status, name="admin_performance_data_status"),
    
    # AI Prompt Sandbox - Admin tool for testing AI prompts
    path("admin/ai-sandbox/", ai_sandbox.ai_sandbox_home, name="ai_sandbox_home"),
    path("admin/ai-sandbox/edit/", ai_sandbox.ai_sandbox_edit, name="ai_sandbox_edit"),
    path("admin/ai-sandbox/edit/<uuid:prompt_id>/", ai_sandbox.ai_sandbox_edit, name="ai_sandbox_edit"),
    path("admin/ai-sandbox/test/<uuid:prompt_id>/", ai_sandbox.ai_sandbox_test, name="ai_sandbox_test"),
    path("admin/ai-sandbox/test-page/<uuid:prompt_id>/", ai_sandbox.ai_sandbox_test_page, name="ai_sandbox_test_page"),
    path("admin/ai-sandbox/get-documents/", ai_sandbox.ai_sandbox_get_documents, name="ai_sandbox_get_documents"),
    path("admin/ai-sandbox/commit/<uuid:prompt_id>/", ai_sandbox.ai_sandbox_commit, name="ai_sandbox_commit"),
    path("admin/ai-sandbox/duplicate/<uuid:prompt_id>/", ai_sandbox.ai_sandbox_duplicate, name="ai_sandbox_duplicate"),
    path("admin/ai-sandbox/delete/<uuid:prompt_id>/", ai_sandbox.ai_sandbox_delete, name="ai_sandbox_delete"),
    path("admin/ai-sandbox/create-defaults/", ai_sandbox.ai_sandbox_create_defaults, name="ai_sandbox_create_defaults"),
    
    # Default admin URLs
    path("admin/", admin.site.urls),
    
    # Social Auth URLs (Google OAuth)
    path('oauth/', include('social_django.urls', namespace='social')),
    
    # Other URLs
    path('', include('core.urls')),  # Add the core app URLs here
    path('api/audit/', include('audit.urls')),  # Add the audit app URLs
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
else:
    # Serve static files in production (Docker environment)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

# Catch-all pattern for handling invalid URLs - only handle URLs not handled by other patterns
# The 404 view will now handle redirecting URLs without trailing slashes
urlpatterns += [
    # This will only be reached if no other URL pattern matches
    re_path(r'^.*$', custom_404_view, name='catch_all')
]

# Custom error handlers
handler404 = 'core.views.error_views.custom_404_view'
handler500 = 'core.views.error_views.custom_500_view'
