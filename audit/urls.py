from django.urls import path
from .views import AuditLogViewSet, AuditLogView, ContentTypeListView, BusinessUsersView, TeamMembersView
from rest_framework.routers import DefaultRouter

router = DefaultRouter()

urlpatterns = [
    path('', AuditLogView.as_view(), name='audit_logs_dashboard'),
    path('logs/', AuditLogViewSet.as_view({'get': 'list'}), name='audit-logs-list'),
    path('content-types/', ContentTypeListView.as_view(), name='content-types'),
    path('businesses/<uuid:business_id>/users/', BusinessUsersView.as_view(), name='business-users'),
    path('users/team-members/', TeamMembersView.as_view(), name='team-members'),
] 