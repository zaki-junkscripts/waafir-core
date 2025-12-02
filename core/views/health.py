"""
Health check view for ALB health checks
"""
from django.http import JsonResponse
from django.db import connection
from django.conf import settings
from django.views.decorators.http import require_http_methods


@require_http_methods(["GET", "HEAD"])
def health_check(request):
    """
    Simple health check endpoint for load balancer
    Returns 200 if the application is healthy, 503 otherwise
    Bypasses ALLOWED_HOSTS check for ALB health checks
    """
    # Bypass ALLOWED_HOSTS validation for health checks
    request.META['HTTP_HOST'] = request.get_host().split(':')[0]
    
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

