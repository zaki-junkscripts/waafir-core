"""
Middleware to bypass ALLOWED_HOSTS validation for health check endpoint
This allows ALB health checks to work even when using private IPs
"""
from django.http import JsonResponse
from django.db import connection


class HealthCheckMiddleware:
    """
    Middleware that handles /health endpoint before ALLOWED_HOSTS validation
    This must be placed before CommonMiddleware in MIDDLEWARE settings
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Handle health check endpoint before ALLOWED_HOSTS validation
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

