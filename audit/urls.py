from django.urls import path, include
from .views import AuditLogViewSet, AuditLogView, ContentTypeListView, BusinessUsersView, TeamMembersView
from rest_framework.routers import DefaultRouter
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect

# Set up the router properly with registering the viewset
router = DefaultRouter()
router.register(r'logs', AuditLogViewSet, basename='audit-logs')

urlpatterns = [
    path('', AuditLogView.as_view(), name='audit_logs_dashboard'),
    # Use the router's URLs which correctly initializes the viewset
    path('', include(router.urls)),
    path('content-types/', ContentTypeListView.as_view(), name='content-types'),
    path('businesses/<uuid:business_id>/users/', BusinessUsersView.as_view(), name='business-users'),
    path('users/team-members/', TeamMembersView.as_view(), name='team-members'),
] 