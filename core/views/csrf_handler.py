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
    
    # For regular form submissions, prevent infinite loops
    # If we're already on the CSRF error page, redirect to home/login instead
    if request.path == '/403-csrf/' or 'csrf' in request.path.lower():
        from django.shortcuts import redirect
        if request.user.is_authenticated:
            return redirect('dashboard')
        else:
            return redirect('login')
    
    # Get the referer URL, but only if it's a GET request and different from current path
    referer = request.META.get('HTTP_REFERER')
    
    # Only use referer if it's a GET request and different from current path
    # For POST requests or if referer is same as current path, redirect to dashboard/login
    if request.method == 'POST' or (referer and referer == request.build_absolute_uri()):
        from django.shortcuts import redirect
        if request.user.is_authenticated:
            return redirect('dashboard')
        else:
            return redirect('login')
    
    # If no referer or referer is invalid, redirect to dashboard/login
    if not referer:
        from django.shortcuts import redirect
        if request.user.is_authenticated:
            return redirect('dashboard')
        else:
            return redirect('login')
    
    context = {
        'referer': referer,
        'user': request.user,  # Pass user to template for authentication check
    }
    
    return render(request, '403_csrf.html', context, status=403)

