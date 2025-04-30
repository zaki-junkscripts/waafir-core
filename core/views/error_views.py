from django.shortcuts import render
from django.urls import resolve, Resolver404

def custom_404_view(request, exception=None):
    """
    Custom 404 error page handler.
    
    Args:
        request: The HTTP request object
        exception: The exception that triggered the 404 error
        
    Returns:
        HttpResponse: Rendered 404 template with status 404
    """
    # Check if the URL matches any known pattern
    try:
        resolver = resolve(request.path_info)
        # If this is our catch-all pattern and not another valid URL, show 404
        if resolver.url_name == 'catch_all':
            return render(request, '404.html', status=404)
        # Otherwise, let normal view processing continue
        return resolver.func(request)
    except Resolver404:
        # If URL doesn't match any pattern, it's a genuine 404
        return render(request, '404.html', status=404)

def custom_500_view(request, *args, **kwargs):
    """
    Custom 500 error page handler.
    
    Args:
        request: The HTTP request object
        
    Returns:
        HttpResponse: Rendered 500 template with status 500
    """
    return render(request, '500.html', status=500) 