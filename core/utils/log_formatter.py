"""
Custom log formatter that includes correlation IDs in log messages.
"""
import logging
import threading


class CorrelationIDFormatter(logging.Formatter):
    """
    Custom formatter that includes correlation ID in log messages.
    Uses the shared CorrelationIDFilter instance to access the correlation ID.
    """
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Don't create our own thread-local - use the shared filter instance
    
    def format(self, record):
        """Format the log record, adding correlation ID if available."""
        # Try to get correlation ID from the record (set by the filter)
        correlation_id = getattr(record, 'correlation_id', None)
        
        # If not set by filter, try to get from the shared filter instance
        if not correlation_id or correlation_id == 'N/A':
            try:
                # Get the shared filter instance and check its thread-local storage
                filter_instance = get_correlation_filter()
                correlation_id = filter_instance.get_correlation_id()
            except Exception:
                correlation_id = None
        
        # Add correlation ID to the record
        if correlation_id:
            record.correlation_id = correlation_id
        else:
            record.correlation_id = 'N/A'
        
        # Call parent format method
        return super().format(record)


class CorrelationIDFilter(logging.Filter):
    """
    Log filter that adds correlation ID to log records from thread-local storage.
    This works in conjunction with the CorrelationIDMiddleware.
    """
    
    def __init__(self):
        super().__init__()
        self.local = threading.local()
    
    def set_correlation_id(self, correlation_id):
        """Set the correlation ID for the current thread."""
        self.local.correlation_id = correlation_id
    
    def get_correlation_id(self):
        """Get the correlation ID for the current thread, or None if not set."""
        return getattr(self.local, 'correlation_id', None)
    
    def filter(self, record):
        """Add correlation ID to the log record."""
        # Always use the shared singleton instance to get correlation ID
        # This ensures we're using the same instance that the middleware sets
        try:
            shared_filter = get_correlation_filter()
            correlation_id = shared_filter.get_correlation_id()
        except Exception:
            correlation_id = None
        
        if correlation_id:
            record.correlation_id = correlation_id
        else:
            record.correlation_id = 'N/A'
        return True


# Global singleton instance - shared by middleware, logging, and utility functions
_correlation_filter_instance = None

def get_correlation_filter():
    """
    Get the global correlation filter instance (singleton pattern).
    This ensures all parts of the application use the same filter instance.
    """
    global _correlation_filter_instance
    if _correlation_filter_instance is None:
        _correlation_filter_instance = CorrelationIDFilter()
    return _correlation_filter_instance

