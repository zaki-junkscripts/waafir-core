from django.urls import path
from .views import AuditLogViewSet, AuditLogView, ContentTypeListView
from rest_framework.routers import DefaultRouter

router = DefaultRouter()

urlpatterns = [
    path('', AuditLogView.as_view(), name='audit-logs'),
    path('logs/', AuditLogViewSet.as_view({'get': 'list'}), name='audit-logs-list'),
    path('content-types/', ContentTypeListView.as_view(), name='content-types'),
] 