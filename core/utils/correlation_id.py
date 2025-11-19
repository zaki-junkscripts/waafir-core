"""
Utility functions for accessing correlation IDs in views and other code.
"""
import logging

logger = logging.getLogger(__name__)


def get_correlation_id():
    """
    Get the correlation ID for the current request thread.
    
    Returns:
        str: The correlation ID, or None if not set (e.g., outside request context)
    
    Example:
        from core.utils.correlation_id import get_correlation_id
        
        correlation_id = get_correlation_id()
        logger.info(f"Processing request with correlation ID: {correlation_id}")
    """
    from core.utils.log_formatter import get_correlation_filter
    filter_instance = get_correlation_filter()
    return filter_instance.get_correlation_id()

