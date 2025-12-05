"""
Basic Authentication Middleware for non-production environments
Protects the application with HTTP Basic Authentication
"""
import base64
import os
from django.http import HttpResponse
from django.conf import settings


class BasicAuthMiddleware:
    """
    Middleware that implements HTTP Basic Authentication
    Skips authentication for /health endpoint
    """
    def __init__(self, get_response):
        self.get_response = get_response
        # Get credentials from environment variables
        self.username = os.getenv('BASIC_AUTH_USERNAME', 'admin')
        self.password = os.getenv('BASIC_AUTH_PASSWORD', 'changeme')
        
        # Only enable in non-production environments
        self.enabled = os.getenv('ENABLE_BASIC_AUTH', 'true').lower() == 'true'

    def __call__(self, request):
        # Skip basic auth if disabled
        if not self.enabled:
            return self.get_response(request)
        
        # Skip basic auth for health check endpoint and public API endpoints
        if request.path in ['/health', '/health/', '/api/contact/', '/api/contact']:
            return self.get_response(request)
        
        # Skip basic auth for dataroom get-file-securely endpoint (with or without trailing slash)
        if '/dataroom/document/' in request.path and '/get-file-securely' in request.path:
            return self.get_response(request)
        
        # Check for Authorization header
        auth_header = request.META.get('HTTP_AUTHORIZATION', '')
        
        if auth_header.startswith('Basic '):
            # Extract and decode credentials
            try:
                encoded = auth_header.split(' ')[1]
                decoded = base64.b64decode(encoded).decode('utf-8')
                username, password = decoded.split(':', 1)
                
                # Validate credentials
                if username == self.username and password == self.password:
                    # Credentials are valid, continue with request
                    return self.get_response(request)
            except (ValueError, IndexError):
                pass
        
        # Invalid or missing credentials - return 401 Unauthorized
        response = HttpResponse('Authentication required', status=401)
        response['WWW-Authenticate'] = 'Basic realm="Waafir Application"'
        return response

