"""
Custom CSRF failure handler that reloads the page instead of showing 403 error.
This provides a better user experience when CSRF cookies expire.
"""
from django.http import JsonResponse
from django.shortcuts import render
import logging

logger = logging.getLogger(__name__)


def csrf_failure_view(request, reason=""):
    """
    Custom CSRF failure handler that reloads the page instead of showing 403 error.
    
    For AJAX requests: Returns JSON response that triggers page reload
    For regular requests: Renders a professional template with auto-reload
    
    Args:
        request: The request object
        reason: The reason for CSRF failure (optional)
    """
    logger.warning(
        f"CSRF verification failed for {request.path} - User: {request.user.email if request.user.is_authenticated else 'Anonymous'}, "
        f"Method: {request.method}, Reason: {reason}"
    )
    
    # Check if this is an AJAX request
    is_ajax = (
        request.headers.get('X-Requested-With') == 'XMLHttpRequest' or
        request.content_type == 'application/json' or
        request.META.get('HTTP_ACCEPT', '').startswith('application/json')
    )
    
    if is_ajax:
        # For AJAX requests, return JSON that tells frontend to reload
        return JsonResponse({
            'error': 'CSRF verification failed. Please refresh the page and try again.',
            'reload': True,
            'status': 403
        }, status=403)
    
    # For regular form submissions, render the template with auto-reload
    # Get the referer URL or default to current path
    referer = request.META.get('HTTP_REFERER', request.path)
    
    context = {
        'referer': referer,
    }
    
    return render(request, '403_csrf.html', context, status=403)

