from django.contrib import admin
from auditlog.models import LogEntry
from .admin_filters import ActionFilter, ResourceTypeFilter, DateRangeFilter
from .models import LogEntryMaskedEmail
import sys
import json
from django.utils.html import format_html, escape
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
    Display actor name with masked email in brackets.
    All user-controlled content is properly escaped to prevent XSS.
    format_html() automatically escapes its arguments.
    """
    try:
        masked_info = obj.masked_email_info
    
        if masked_info.user_name and masked_info.masked_email:
            # format_html() automatically escapes arguments passed to {} placeholders
            return format_html('{} <span style="color: #666;">({})</span>', 
                             str(masked_info.user_name), 
                             str(masked_info.masked_email))
        elif masked_info.masked_email:
            # format_html() automatically escapes arguments
            return format_html('<span style="color: #666;">{}</span>', 
                             str(masked_info.masked_email))
    except LogEntryMaskedEmail.DoesNotExist:
        pass
    
    # Escape actor name to prevent XSS (not using format_html here, so escape manually)
    actor_str = "System (Automated Action)" if str(obj.actor) == "None" else str(obj.actor)
    return escape(actor_str)

get_actor_with_email.short_description = "Actor"
DefaultLogEntryAdmin.get_actor_with_email = get_actor_with_email

def get_changes_display(self, obj):
    """
    Return the changes in a human readable format, with simplified messages for create/delete.
    All user-controlled content is properly escaped to prevent XSS.
    """
    try:
        # For delete actions, just show "Deleted: resource_name"
        if obj.action == 2:  # DELETE
            # Escape object_repr to prevent XSS
            escaped_repr = escape(str(obj.object_repr)) if obj.object_repr else ""
            return f"Deleted: {escaped_repr}"
            
        # For create actions, just show "Created: resource_name"
        if obj.action == 0:  # CREATE
            # Escape object_repr to prevent XSS
            escaped_repr = escape(str(obj.object_repr)) if obj.object_repr else ""
            return mark_safe(f"Created: {escaped_repr}")
            
        # For updates, show the changes
        if not obj.changes:
            return "-"
        if isinstance(obj.changes, str):
            changes = json.loads(obj.changes)
        else:
            changes = obj.changes
            
        # Convert changes to human readable format
        # Escape all values to prevent XSS attacks
        formatted_changes = []
        for field, values in changes.items():
            # Escape field name
            escaped_field = escape(str(field))
            
            if isinstance(values, list) and len(values) == 2:
                old_value, new_value = values
                # Escape both old and new values
                escaped_old = escape(str(old_value)) if old_value not in [None, "None", ""] else ""
                escaped_new = escape(str(new_value)) if new_value is not None else ""
                
                if old_value in [None, "None", ""]:
                    formatted_changes.append(f"{escaped_field}: {escaped_new}")
                else:
                    formatted_changes.append(f"{escaped_field}: {escaped_old} → {escaped_new}")
            else:
                # Escape the value
                escaped_value = escape(str(values)) if values is not None else ""
                formatted_changes.append(f"{escaped_field}: {escaped_value}")
                
        return ", ".join(formatted_changes)
    except Exception:
        return "-"

get_changes_display.short_description = "Changes"
DefaultLogEntryAdmin.get_changes_display = get_changes_display

def get_object_repr_display(self, obj):
    """
    Display object representation with proper HTML escaping to prevent XSS.
    All user-controlled content is escaped to ensure security.
    """
    if obj.object_repr:
        # Escape all content to prevent XSS attacks
        # Never use mark_safe() on user-controlled content
        return escape(obj.object_repr)
    return "-"
get_object_repr_display.short_description = "Message"
DefaultLogEntryAdmin.get_object_repr_display = get_object_repr_display

# No need to register again as it's already registered by auditlog
