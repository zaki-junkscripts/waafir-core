"""
Chart caching utilities for improving performance and reducing S3 API calls.
"""
import hashlib
import json
from django.core.cache import cache
from django.conf import settings
import logging

logger = logging.getLogger(__name__)

# Cache timeout in seconds - loaded from settings
CHART_CACHE_TIMEOUT = getattr(settings, 'CHART_CACHE_TIMEOUT', 3600)  # Default 1 hour

def get_cache_key(prefix, startup_id, data_type, **kwargs):
    """
    Generate a unique cache key for chart data.
    
    Args:
        prefix (str): Cache key prefix
        startup_id (str): Startup ID
        data_type (str): Type of data/chart
        **kwargs: Additional parameters to include in cache key
    
    Returns:
        str: Unique cache key
    """
    # Create a hash of the parameters to ensure unique keys
    param_str = json.dumps(kwargs, sort_keys=True) if kwargs else ""
    key_string = f"{prefix}:{startup_id}:{data_type}:{param_str}"
    return hashlib.md5(key_string.encode()).hexdigest()

def get_cached_chart(cache_key):
    """
    Retrieve a cached chart HTML or data.
    
    Args:
        cache_key (str): Cache key to retrieve
        
    Returns:
        tuple: (cached_data, is_cached) where is_cached is boolean
    """
    try:
        cached_data = cache.get(cache_key)
        if cached_data is not None:
            logger.info(f"Cache HIT for key: {cache_key}")
            return cached_data, True
        else:
            logger.info(f"Cache MISS for key: {cache_key}")
            return None, False
    except Exception as e:
        logger.warning(f"Error retrieving from cache: {e}")
        return None, False

def set_cached_chart(cache_key, data):
    """
    Store chart HTML or data in cache.
    
    Args:
        cache_key (str): Cache key to store under
        data: Data to cache (HTML string, DataFrame, etc.)
    """
    try:
        cache.set(cache_key, data, CHART_CACHE_TIMEOUT)
        logger.info(f"Successfully cached data for key: {cache_key}")
    except Exception as e:
        logger.warning(f"Error setting cache: {e}")

def clear_chart_cache(startup_id=None, data_type=None):
    """
    Clear chart cache for a specific startup or data type.
    
    Args:
        startup_id (str, optional): Specific startup ID to clear
        data_type (str, optional): Specific data type to clear
    """
    try:
        if startup_id and data_type:
            # Clear specific cache
            pattern = f"chart:*:{startup_id}:{data_type}:*"
            # Note: Django's cache framework doesn't support pattern deletion
            # This is a limitation of the file-based cache backend
            logger.info(f"Cache clear requested for pattern: {pattern}")
        elif startup_id:
            # Clear all cache for a startup
            logger.info(f"Cache clear requested for startup: {startup_id}")
        else:
            # Clear all chart cache
            cache.clear()
            logger.info("All chart cache cleared")
    except Exception as e:
        logger.warning(f"Error clearing cache: {e}")

def cache_chart_data(func):
    """
    Decorator to cache chart data and HTML generation.
    
    This decorator will:
    1. Check if data exists in cache
    2. If cached, return the cached data
    3. If not cached, execute the function and cache the result
    
    Usage:
        @cache_chart_data
        def create_demographic_chart(df):
            # Chart generation logic
            return chart_html
    """
    def wrapper(*args, **kwargs):
        # Extract startup_id from kwargs or first argument
        startup_id = kwargs.get('startup_id')
        if not startup_id and args:
            # Try to extract from first argument if it's a DataFrame
            if hasattr(args[0], 'get') and callable(args[0].get):
                startup_id = args[0].get('startup_id', 'unknown')
            else:
                startup_id = 'unknown'
        
        # Generate cache key based on function name and parameters
        cache_key = get_cache_key(
            prefix="chart",
            startup_id=startup_id or 'unknown',
            data_type=func.__name__,
            args_hash=hash(str(args)),
            kwargs_hash=hash(str(sorted(kwargs.items())))
        )
        
        # Try to get from cache first
        cached_result, is_cached = get_cached_chart(cache_key)
        if is_cached:
            return cached_result
        
        # If not in cache, execute function and cache result
        try:
            result = func(*args, **kwargs)
            if result is not None:
                set_cached_chart(cache_key, result)
            return result
        except Exception as e:
            logger.error(f"Error in cached function {func.__name__}: {e}")
            # Return cached result if available, otherwise re-raise
            if cached_result:
                logger.info(f"Returning cached result due to error: {e}")
                return cached_result
            raise
    
    return wrapper
