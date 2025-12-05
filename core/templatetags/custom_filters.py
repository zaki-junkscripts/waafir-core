from django import template
import os
from urllib.parse import urlparse

register = template.Library()

@register.filter(name='filename')
def filename(value):
    """Extract filename from a URL path"""
    if not value:
        return ""
    
    try:
        # Parse the URL
        parsed_url = urlparse(value)
        
        # Extract the path component
        path = parsed_url.path
        
        # Get the filename from the path
        filename = os.path.basename(path)
        
        # If we couldn't extract a filename, return the last part of the path
        if not filename and path:
            filename = path.split('/')[-1]
            
        # If still no filename, return a placeholder
        if not filename:
            return "Document"
            
        return filename
    except:
        # If any error occurs, return a placeholder
        return "Document"

@register.filter(name='endswith')
def endswith(value, suffix):
    """Check if a string ends with the given suffix"""
    if not value:
        return False
    
    return value.endswith(suffix)

@register.filter(name='replace')
def replace(value, arg):
    """Replace all occurrences of the first part with the second part"""
    if not value:
        return value

    try:
        # Parse the argument as "old:new"
        if ':' in arg:
            old, new = arg.split(':', 1)
            return value.replace(old, new)
        else:
            return value
    except (ValueError, AttributeError):
        return value 


@register.filter
def underscore_to_space(value):
    if not value:
        return ""
    return value.replace("_", " ").title()


@register.filter
def analytics_dashboard_enabled(business_profile):
    """
    Check if analytics dashboard is enabled for a business profile.
    Uses the same logic as the helper function.
    """
    if not business_profile:
        return False
    
    try:
        from core.utils.settings_helper import is_analytics_dashboard_enabled
        return is_analytics_dashboard_enabled(business_profile)
    except Exception:
        return False

@register.filter(name='unlimited')
def unlimited(value):
    """Show 'Unlimited' for -1 or UNLIMITED values, otherwise show the value"""
    if value is None:
        return "Unlimited"
    try:
        if value == -1:
            return "Unlimited"
        return value
    except (ValueError, AttributeError):
        return value
