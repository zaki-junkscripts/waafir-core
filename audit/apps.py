from django.apps import AppConfig


class AuditConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'audit'
    
    def ready(self):
        """
        Initialize the audit module when Django is ready.
        This will register models for auditing and set up any needed signals.
        """
        # Import the registration function here to avoid circular imports
        from .models_audit import register_models
        
        # Set up signal handler for post_migrate
        from django.db.models.signals import post_migrate
        
        def handle_post_migrate(sender, **kwargs):
            register_models()
        
        # Connect the signal - only do this when the app is ready
        post_migrate.connect(handle_post_migrate, sender=self)
        
        # Also register models now for immediate use
        register_models()
        
        # Import signals
        import audit.signals  # noqa
