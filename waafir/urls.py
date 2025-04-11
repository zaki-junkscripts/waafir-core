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
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from core.views.admin_auth import admin_login, admin_2fa
from core.views.twofactor import resend_otp

# Override the default admin login URL to prevent conflicts
admin.site.site_url = '/'  # Set a default site_url to point to homepage

urlpatterns = [
    # Admin login URLs must come before admin URLs
    path("admin/login/", admin_login, name="admin_login"),
    path("admin/2fa/", admin_2fa, name="admin_2fa"),
    path("admin/2fa/resend/", resend_otp, name="admin_2fa_resend"),
    
    # Default admin URLs
    path("admin/", admin.site.urls),
    
    # Other URLs
    path('', include('core.urls')),  # Add the core app URLs here
    path('api/audit/', include('audit.urls')),  # Add the audit app URLs
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
