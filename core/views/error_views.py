from django.shortcuts import render, redirect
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
    # Get the current path and check if it's missing a trailing slash
    path = request.path_info
    
    # Try resolving the URL with a trailing slash if it doesn't have one
    if not path.endswith('/'):
        try:
            # Check if the URL with a trailing slash exists in our URL patterns
            resolve(f"{path}/")
            # If it resolves without error, redirect to the URL with trailing slash
            return redirect(f"{path}/", permanent=True)
        except Resolver404:
            # If adding a trailing slash still results in a 404, continue with normal flow
            pass
    
    # Check if the URL matches any known pattern
    try:
        resolver = resolve(path)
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