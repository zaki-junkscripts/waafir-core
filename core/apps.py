from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"
    verbose_name = "Organization Management"

    def ready(self):
        # Update model verbose names
        from core.models.business_profile import BusinessProfile
        from core.models.custom_user import CustomUser
        from core.models.user_business_profile import UserBusinessProfile
        
        BusinessProfile._meta.verbose_name = "Organization"
        BusinessProfile._meta.verbose_name_plural = "Organizations"
        CustomUser._meta.verbose_name = "User"
        CustomUser._meta.verbose_name_plural = "Users"
        UserBusinessProfile._meta.verbose_name = "Organization User"
        UserBusinessProfile._meta.verbose_name_plural = "Organization Users"

        # Register signal handlers
        try:
            from . import signals  # noqa: F401
        except Exception:
            # Avoid crashing app if signals import fails; errors will be logged by signal module
            pass
