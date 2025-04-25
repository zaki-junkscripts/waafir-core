from django.shortcuts import render

def custom_404_view(request, exception=None):
    """
    Custom 404 error page handler.
    
    Args:
        request: The HTTP request object
        exception: The exception that triggered the 404 error
        
    Returns:
        HttpResponse: Rendered 404 template with status 404
    """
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