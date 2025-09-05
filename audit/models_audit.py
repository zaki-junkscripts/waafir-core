from auditlog.registry import auditlog
from django.apps import apps

def register_models():
    """
    Register important models for auditing.
    
    This ensures that we keep track of all changes to these models in the audit logs.
    Startup owners will be able to see all these changes for members of their startup.
    """
    # Register core models
    try:
        # Wait for all models to be loaded before registering them
        CustomUser = apps.get_model('core', 'CustomUser')
        BusinessProfile = apps.get_model('core', 'BusinessProfile')
        UserBusinessProfile = apps.get_model('core', 'UserBusinessProfile')
        Document = apps.get_model('core', 'Document')
        DocumentVersion = apps.get_model('core', 'DocumentVersion')
        
        # Register models for auditing
        auditlog.register(CustomUser, exclude_fields=['password', 'last_login'])
        auditlog.register(BusinessProfile)
        auditlog.register(UserBusinessProfile)
        auditlog.register(Document)
        auditlog.register(DocumentVersion, exclude_fields=['file'])
        
        # Register transaction related models if they exist
        try:
            Transaction = apps.get_model('core', 'Transaction')
            auditlog.register(Transaction)
        except LookupError:
            pass
            
        # Register KYC/AML models if they exist
        try:
            KycAmlProfile = apps.get_model('core', 'KycAmlProfile')
            auditlog.register(KycAmlProfile)
        except LookupError:
            pass
            
    except LookupError:
        # Models not loaded yet, this will be called again when ready
        pass 