from django.shortcuts import redirect
from django.contrib import messages
from django.urls import resolve

class AdminRestrictionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # List of URLs that should always be accessible
        exempt_paths = [
            '/admin/',
            '/logout/',
            '/login/',
            '/static/',
            '/media/'
        ]

        # If path is exempt, allow access
        if any(request.path.startswith(path) for path in exempt_paths):
            return self.get_response(request)

        # If user is not authenticated, allow access
        if not request.user.is_authenticated:
            return self.get_response(request)

        # If user is a superuser/admin
        if request.user.is_superuser:
            # Allow access only to admin URLs
            if not request.path.startswith('/admin/'):
                messages.warning(request, 'As an admin user, you can only access the admin interface.')
                return redirect('admin:index')

        return self.get_response(request)

 