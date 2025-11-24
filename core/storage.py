from storages.backends.s3boto3 import S3Boto3Storage
from django.conf import settings

class EncryptedS3Storage(S3Boto3Storage):
    """S3 Storage backend with KMS encryption"""
    
    def __init__(self, *args, **kwargs):
        # Set KMS encryption parameters
        kwargs['server_side_encryption'] = settings.AWS_S3_SERVER_SIDE_ENCRYPTION
        kwargs['bucket_name'] = settings.AWS_STORAGE_BUCKET_NAME
        kwargs['region_name'] = settings.AWS_S3_REGION_NAME
        
        # Add KMS key ID for encryption - use the correct parameter name
        if hasattr(settings, 'AWS_CMK_KEY_ID') and settings.AWS_CMK_KEY_ID:
            kwargs['kms_key_id'] = settings.AWS_CMK_KEY_ID
        
        # Set signature version if specified
        if hasattr(settings, 'AWS_S3_SIGNATURE_VERSION') and settings.AWS_S3_SIGNATURE_VERSION:
            kwargs['signature_version'] = settings.AWS_S3_SIGNATURE_VERSION
            
        super().__init__(*args, **kwargs)
    
    def get_default_settings(self):
        """Override to add KMS encryption settings"""
        default_settings = super().get_default_settings()
        default_settings.update({
            'server_side_encryption': settings.AWS_S3_SERVER_SIDE_ENCRYPTION,
        })
        # Only add KMS key ID if it's set
        if hasattr(settings, 'AWS_CMK_KEY_ID') and settings.AWS_CMK_KEY_ID:
            default_settings['kms_key_id'] = settings.AWS_CMK_KEY_ID
        return default_settings
