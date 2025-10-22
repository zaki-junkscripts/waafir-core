"""
Helper functions for accessing global settings throughout the application.
"""
from django.core.cache import cache
import logging

logger = logging.getLogger(__name__)


def get_global_settings():
    """
    Get the global settings instance.
    Uses caching for performance.
    
    Returns:
        GlobalSettings: The singleton global settings instance
    """
    # Import here to avoid circular imports
    from core.models import GlobalSettings
    
    return GlobalSettings.load()


def is_kyc_required():
    """
    Check if KYC is required for new users.
    This is the main function to use throughout the codebase.
    
    Returns:
        bool: True if KYC is required, False otherwise
    """
    try:
        settings = get_global_settings()
        return settings.kyc_required_for_new_users
    except Exception as e:
        logger.error(f"Error checking KYC requirement: {str(e)}")
        # Default to True (require KYC) for safety in case of errors
        return True


def refresh_global_settings_cache():
    """
    Force refresh the global settings cache.
    Useful after making changes in admin panel.
    """
    cache.delete('global_settings')
    # Reload to populate cache
    get_global_settings()
    logger.info("Global settings cache refreshed")

