"""
Middleware to generate and attach correlation IDs to requests for log tracing.
"""
import uuid
import logging

logger = logging.getLogger(__name__)


def _get_correlation_filter():
    """
    Get the global correlation filter instance.
    """
    from core.utils.log_formatter import get_correlation_filter
    return get_correlation_filter()


class CorrelationIDMiddleware:
    """
    Middleware that generates a unique correlation ID for each request
    and stores it in the request object and thread-local storage for use in logging.
    """
    
    def __init__(self, get_response):
        self.get_response = get_response
    
    def __call__(self, request):
        # Generate or retrieve correlation ID
        # Check if client provided one in headers (useful for distributed systems)
        correlation_id = request.META.get('HTTP_X_CORRELATION_ID')
        
        if not correlation_id:
            # Generate a new UUID-based correlation ID
            correlation_id = str(uuid.uuid4())
        
        # Store in request object for access in views and other middleware
        request.correlation_id = correlation_id
        
        # Add to META for access in logging context
        request.META['CORRELATION_ID'] = correlation_id
        
        # Set in thread-local storage for log formatter
        # This must be done BEFORE any logging happens in the request
        correlation_filter = _get_correlation_filter()
        correlation_filter.set_correlation_id(correlation_id)
        
        # Log that correlation ID is set (informational)
        logger.info(f"Correlation ID set: {correlation_id} for {request.path}")
        
        try:
            # Process the request
            response = self.get_response(request)
        finally:
            # Clear correlation ID from thread-local storage after request
            # to prevent leakage between requests in the same thread
            correlation_filter.set_correlation_id(None)
        
        # Optionally add correlation ID to response headers for client tracking
        response['X-Correlation-ID'] = correlation_id
        
        return response

