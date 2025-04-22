from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"
    verbose_name = "Account Management"

    def ready(self):
        # Update model verbose names
        from core.models.business_profile import BusinessProfile
        from core.models.custom_user import CustomUser
        from core.models.user_business_profile import UserBusinessProfile
        
        BusinessProfile._meta.verbose_name = "Account"
        BusinessProfile._meta.verbose_name_plural = "Accounts"
        CustomUser._meta.verbose_name = "User"
        CustomUser._meta.verbose_name_plural = "Users"
        UserBusinessProfile._meta.verbose_name = "Account User"
        UserBusinessProfile._meta.verbose_name_plural = "Account Users"
