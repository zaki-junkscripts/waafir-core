from django.shortcuts import render
from rest_framework import viewsets, permissions, views
from rest_framework.response import Response
from auditlog.models import LogEntry
from django.contrib.contenttypes.models import ContentType
from rest_framework.pagination import PageNumberPagination
from django.views.generic import TemplateView
from django.contrib.auth.mixins import LoginRequiredMixin
from datetime import datetime
import json

# Create your views here.

# Action mapping
ACTION_MAPPING = {
    'create': 0,
    'update': 1,
    'delete': 2
}

class AuditLogPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100

class ContentTypeListView(views.APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        # Get all content types that have audit logs
        content_types = ContentType.objects.filter(
            id__in=LogEntry.objects.values_list('content_type', flat=True).distinct()
        ).values_list('model', flat=True)
        return Response(list(content_types))

class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = AuditLogPagination

    def get_queryset(self):
        # Get logs only for the current user's actions
        queryset = LogEntry.objects.filter(actor=self.request.user).select_related('content_type', 'actor')
        
        # Filter by content type if specified
        content_type = self.request.query_params.get('content_type', None)
        if content_type:
            try:
                content_type_obj = ContentType.objects.get(model=content_type.lower())
                queryset = queryset.filter(content_type=content_type_obj)
            except ContentType.DoesNotExist:
                pass

        # Filter by action if specified
        action = self.request.query_params.get('action', None)
        if action and action.lower() in ACTION_MAPPING:
            queryset = queryset.filter(action=ACTION_MAPPING[action.lower()])

        # Filter by date range if specified
        date_range = self.request.query_params.get('date_range', None)
        if date_range:
            try:
                start_date_str, end_date_str = date_range.split(' - ')
                start_date = datetime.strptime(start_date_str.strip(), '%m/%d/%Y %H:%M:%S')
                end_date = datetime.strptime(end_date_str.strip(), '%m/%d/%Y %H:%M:%S')
                queryset = queryset.filter(timestamp__range=(start_date, end_date))
            except (ValueError, AttributeError) as e:
                print(f"Date parsing error: {e}")
                pass

        return queryset.order_by('-timestamp')

    def get_change_description(self, log_entry):
        """Generate a human-readable description of what changed."""
        try:
            changes = log_entry.changes
            if isinstance(changes, str):
                changes = json.loads(changes)

            # Get a readable name for the object
            object_name = log_entry.object_repr or f"{log_entry.content_type.model} #{log_entry.object_id}"
            
            # Handle different action types
            if log_entry.action == 0:  # Create
                return f"Created {log_entry.content_type.model}: {object_name}"
                
            elif log_entry.action == 2:  # Delete
                return f"Deleted {log_entry.content_type.model}: {object_name}"
                
            elif log_entry.action == 1:  # Update
                if not changes:
                    return f"Updated {log_entry.content_type.model}: {object_name}"
                
                # Format each change in a readable way
                change_descriptions = []
                for field, value in changes.items():
                    field_name = field.replace('_', ' ').title()
                    
                    if isinstance(value, list) and len(value) == 2:
                        old_val, new_val = value
                        # Handle empty or null values
                        if old_val in [None, "", "null", "None"]:
                            change_descriptions.append(f"Set {field_name} to '{new_val}'")
                        elif new_val in [None, "", "null", "None"]:
                            change_descriptions.append(f"Cleared {field_name}")
                        else:
                            change_descriptions.append(f"Changed {field_name} from '{old_val}' to '{new_val}'")
                    elif isinstance(value, dict) and 'old' in value and 'new' in value:
                        old_val, new_val = value['old'], value['new']
                        if old_val in [None, "", "null", "None"]:
                            change_descriptions.append(f"Set {field_name} to '{new_val}'")
                        elif new_val in [None, "", "null", "None"]:
                            change_descriptions.append(f"Cleared {field_name}")
                        else:
                            change_descriptions.append(f"Changed {field_name} from '{old_val}' to '{new_val}'")
                
                if change_descriptions:
                    changes_text = "; ".join(change_descriptions)
                    return f"{object_name}: {changes_text}"
                
            return f"Modified {log_entry.content_type.model}: {object_name}"
            
        except (json.JSONDecodeError, AttributeError) as e:
            return f"Changes not available for {log_entry.content_type.model} #{log_entry.object_id}"

    def list(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        page = self.paginate_queryset(queryset)
        
        if page is not None:
            data = [{
                'id': log.id,
                'action': log.get_action_display(),
                'content_type': log.content_type.model if log.content_type else None,
                'object_id': log.object_id,
                'object_repr': log.object_repr,
                'description': self.get_change_description(log),
                'timestamp': log.timestamp,
            } for log in page]
            return self.get_paginated_response(data)

        data = [{
            'id': log.id,
            'action': log.get_action_display(),
            'content_type': log.content_type.model if log.content_type else None,
            'object_id': log.object_id,
            'object_repr': log.object_repr,
            'description': self.get_change_description(log),
            'timestamp': log.timestamp,
        } for log in queryset]
        return Response(data)

class AuditLogView(LoginRequiredMixin, TemplateView):
    template_name = 'audit/audit_logs.html'
