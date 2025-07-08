from django.contrib import admin
from auditlog.models import LogEntry
from .admin_filters import ActionFilter, ResourceTypeFilter, DateRangeFilter
from .models import LogEntryMaskedEmail
import sys
import json
from django.utils.html import format_html
from django.utils.safestring import mark_safe

# Register the LogEntryMaskedEmail model
admin.site.register(LogEntryMaskedEmail)

# We need to monkey patch the admin if it's already registered
from auditlog.admin import LogEntryAdmin as DefaultLogEntryAdmin

# Keep a reference to the original get_queryset method
original_get_queryset = DefaultLogEntryAdmin.get_queryset

# Customize the existing LogEntryAdmin by monkey patching
DefaultLogEntryAdmin.list_filter = [
    ActionFilter,
    ResourceTypeFilter,
    ('timestamp', DateRangeFilter)
]
DefaultLogEntryAdmin.list_display = ['timestamp', 'resource_type', 'get_action_display', 'get_actor_with_email', 'get_changes_display', 'get_object_repr_display']
DefaultLogEntryAdmin.search_fields = ['actor__email', 'changes', 'object_repr', 'masked_email_info__masked_email', 'masked_email_info__user_name']
DefaultLogEntryAdmin.date_hierarchy = 'timestamp'
DefaultLogEntryAdmin.list_per_page = 20

# Add our custom methods to the existing admin
def resource_type(self, obj):
    if obj.content_type:
        return obj.content_type.model.title()
    return "-"
resource_type.short_description = "Resource Type"
DefaultLogEntryAdmin.resource_type = resource_type

def get_action_display(self, obj):
    if obj.action == 0:
        return "Create"
    elif obj.action == 1:
        return "Update"
    elif obj.action == 2:
        return "Delete"
    elif obj.action == 3:
        return "Access"
    return str(obj.action)
get_action_display.short_description = "Action"
DefaultLogEntryAdmin.get_action_display = get_action_display

def get_actor_with_email(self, obj):
    """
    Display actor name with masked email in brackets
    """
    try:
        masked_info = obj.masked_email_info
    
        if masked_info.user_name and masked_info.masked_email:
            return format_html('{} <span style="color: #666;">({})</span>', 
                             masked_info.user_name, 
                             masked_info.masked_email)
        elif masked_info.masked_email:
            return format_html('<span style="color: #666;">{}</span>', 
                             masked_info.masked_email)
    except LogEntryMaskedEmail.DoesNotExist:
        pass
    
    return "System (Automated Action)" if str(obj.actor) == "None" else str(obj.actor)

get_actor_with_email.short_description = "Actor"
DefaultLogEntryAdmin.get_actor_with_email = get_actor_with_email

def get_changes_display(self, obj):
    """
    Return the changes in a human readable format, with simplified messages for create/delete
    """
    try:
        # For delete actions, just show "Deleted: resource_name"
        if obj.action == 2:  # DELETE
            return f"Deleted: {obj.object_repr}"
            
        # For create actions, just show "Created: resource_name"
        if obj.action == 0:  # CREATE
            return f"Created: {obj.object_repr}"
            
        # For updates, show the changes
        if not obj.changes:
            return "-"
        if isinstance(obj.changes, str):
            changes = json.loads(obj.changes)
        else:
            changes = obj.changes
            
        # Convert changes to human readable format
        formatted_changes = []
        for field, values in changes.items():
            if isinstance(values, list) and len(values) == 2:
                old_value, new_value = values
                if old_value in [None, "None", ""]:
                    formatted_changes.append(f"{field}: {new_value}")
                else:
                    formatted_changes.append(f"{field}: {old_value} → {new_value}")
            else:
                formatted_changes.append(f"{field}: {values}")
                
        return ", ".join(formatted_changes)
    except Exception:
        return "-"

get_changes_display.short_description = "Changes"
DefaultLogEntryAdmin.get_changes_display = get_changes_display

def get_object_repr_display(self, obj):
    # If object_repr contains HTML tags, allow it to render
    if obj.object_repr and ('<' in obj.object_repr and '>' in obj.object_repr):
        return mark_safe(obj.object_repr)
    return obj.object_repr or "-"
get_object_repr_display.short_description = "Message"
DefaultLogEntryAdmin.get_object_repr_display = get_object_repr_display

# No need to register again as it's already registered by auditlog

