"""
Middleware to bypass ALLOWED_HOSTS validation for health check endpoint
This allows ALB health checks to work even when using private IPs

IMPORTANT: This middleware MUST be placed BEFORE SecurityMiddleware in MIDDLEWARE settings
to intercept health check requests before ALLOWED_HOSTS validation occurs.
"""
from django.http import JsonResponse
from django.db import connection
from django.conf import settings


class HealthCheckMiddleware:
    """
    Middleware that handles /health endpoint before ALLOWED_HOSTS validation
    This must be placed BEFORE SecurityMiddleware in MIDDLEWARE settings
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def process_request(self, request):
        """
        Process request before SecurityMiddleware validates ALLOWED_HOSTS
        This method runs before SecurityMiddleware's process_request
        """
        # Handle health check endpoint before ALLOWED_HOSTS validation
        if request.path == '/health' or request.path == '/health/':
            # Set a valid host in request.META to bypass ALLOWED_HOSTS check
            # This must be done before SecurityMiddleware processes the request
            allowed_hosts = getattr(settings, 'ALLOWED_HOSTS', [])
            if allowed_hosts:
                # Use the first allowed host (prefer ALB hostname if available)
                valid_host = None
                for host in allowed_hosts:
                    if 'elb.amazonaws.com' in host or 'waafir.io' in host:
                        valid_host = host.split(':')[0] if ':' in host else host
                        break
                if not valid_host:
                    valid_host = allowed_hosts[0].split(':')[0] if ':' in allowed_hosts[0] else allowed_hosts[0]
                request.META['HTTP_HOST'] = valid_host
            else:
                request.META['HTTP_HOST'] = 'localhost'
            # Return None to continue processing (will reach __call__ method)
            return None

    def __call__(self, request):
        # Handle health check endpoint
        if request.path == '/health' or request.path == '/health/':
            try:
                # Check database connectivity
                with connection.cursor() as cursor:
                    cursor.execute("SELECT 1")
                    cursor.fetchone()
                
                # Return healthy status
                return JsonResponse({
                    'status': 'healthy',
                    'service': 'django',
                    'database': 'connected'
                }, status=200)
            except Exception as e:
                # Return unhealthy status if database check fails
                return JsonResponse({
                    'status': 'unhealthy',
                    'service': 'django',
                    'error': str(e)
                }, status=503)
        
        # For all other requests, continue with normal processing
        return self.get_response(request)

