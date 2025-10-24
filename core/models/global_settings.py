from django.db import models
from django.core.cache import cache
from .base_model import BaseModel

class GlobalSettings(BaseModel):
    """
    Global settings for the platform. This is a singleton model - only one instance should exist.
    All global configuration that affects user experience should be stored here.
    """
    
    # Compliance Settings
    kyc_required_for_new_users = models.BooleanField(
        default=True,
        verbose_name="Require KYC for New Users",
        help_text="When enabled, all new users must complete KYC/AML verification during onboarding. "
                  "When disabled, KYC step is completely hidden and users can operate without KYC verification."
    )
    
    # Analytics Dashboard Settings
    analytics_dashboard_enabled = models.BooleanField(
        default=True,
        verbose_name="Enable Analytics Dashboard by Default",
        help_text="When enabled, new customers will have analytics dashboard access by default. "
                  "When disabled, analytics dashboards are hidden unless explicitly enabled per customer."
    )
    
    # Future settings can be added here
    # maintenance_mode = models.BooleanField(default=False, help_text="Enable maintenance mode")
    # email_notifications_enabled = models.BooleanField(default=True, help_text="Enable email notifications")
    # max_file_upload_size_mb = models.IntegerField(default=100, help_text="Maximum file upload size in MB")
    
    class Meta:
        verbose_name = "Global Setting"
        verbose_name_plural = "Global Settings"
        db_table = 'global_settings'
    
    def save(self, *args, **kwargs):
        """
        Ensure only one instance exists (singleton pattern)
        Clear cache on save to ensure settings are up-to-date
        """
        # Delete any existing instances
        if not self.pk and GlobalSettings.objects.exists():
            # If trying to create a new instance when one exists, update the existing one instead
            existing = GlobalSettings.objects.first()
            self.pk = existing.pk
        
        # Clear the cache when settings are updated
        cache.delete('global_settings')
        
        super().save(*args, **kwargs)
    
    def delete(self, *args, **kwargs):
        """
        Prevent deletion of the singleton instance
        """
        # Don't allow deletion - instead reset to defaults
        self.kyc_required_for_new_users = True
        self.save()
        # Clear cache
        cache.delete('global_settings')
    
    @classmethod
    def load(cls):
        """
        Load the global settings instance. Creates one if it doesn't exist.
        Uses caching for performance.
        """
        # Try to get from cache first
        settings = cache.get('global_settings')
        if settings is None:
            # Get or create the singleton instance
            settings, created = cls.objects.get_or_create(pk=1)
            # Cache for 5 minutes
            cache.set('global_settings', settings, 300)
            
            if created:
                # Log that we created default settings
                import logging
                logger = logging.getLogger(__name__)
                logger.info("Created default global settings with KYC enabled")
        
        return settings
    
    def __str__(self):
        return "Global Platform Settings"

