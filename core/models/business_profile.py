from django.db import models
import uuid
from .base_model import BaseModel
from django.core.exceptions import ValidationError
from django.conf import settings
from cryptography.fernet import Fernet
from datetime import datetime
import re


def validate_website_domain(value):
    """
    Custom validator to ensure proper domain structure in URLs.
    Rejects malformed domains like:
    - https://..com (consecutive dots)
    - .example.com (starting with dot)
    - example..com (double dots)
    - domains with invalid characters
    """
    import logging
    logger = logging.getLogger(__name__)
    
    if not value:
        return
            
    # First check for invalid characters before the protocol
    if not re.match(r'^https?://', value, re.IGNORECASE):
        raise ValidationError('URL must start with http:// or https://')
        
    # Extract domain from URL (handle port numbers)
    url_pattern = r'^https?://([^/:]+)'
    match = re.match(url_pattern, value, re.IGNORECASE)
    
    if not match:
        logger.warning(f"Invalid URL format: {value}")
        raise ValidationError('Invalid URL format')
        
    domain = match.group(1)
    logger.debug(f"Extracted domain: {domain}")
    
    # Check for malformed domain patterns
    if (
        domain.startswith('.') or  # Domain starting with dot
        domain.endswith('.') or   # Domain ending with dot
        '..' in domain or         # Consecutive dots
        domain.count('.') == 0 or # No dots (invalid domain)
        re.search(r'[^a-zA-Z0-9.-]', domain) or  # Invalid characters
        domain.startswith('-') or domain.endswith('-') or  # Domain starting/ending with hyphen
        any(part == '' for part in domain.split('.'))  # Empty parts between dots
    ):
        logger.warning(f"Invalid domain format detected: {domain}")
        raise ValidationError(
            'Invalid domain format. Domain cannot contain consecutive dots, '
            'start/end with dots or hyphens, or have empty segments.'
        )
    
    # Validate each domain part
    parts = domain.split('.')
    logger.debug(f"Domain parts: {parts}")
    
    # Check TLD (last part) has at least 2 characters and is not numeric or common invalid patterns
    tld = parts[-1].lower()
    if len(tld) < 2:
        logger.warning(f"Invalid TLD length: {tld}")
        raise ValidationError('Top-level domain must be at least 2 characters long')
    
    # Reject common invalid TLD patterns
    if tld.isdigit() or tld in ['www', 'localhost', 'local', 'test', 'invalid']:
        logger.warning(f"Invalid TLD pattern: {tld}")
        raise ValidationError('Invalid top-level domain')
        
    for part in parts:
        if len(part) == 0 or len(part) > 63:  # RFC compliance
            logger.warning(f"Invalid domain part length: {part}")
            raise ValidationError('Domain parts must be 1-63 characters long')
        if part.startswith('-') or part.endswith('-'):
            logger.warning(f"Invalid domain part with hyphen: {part}")
            raise ValidationError('Domain parts cannot start or end with hyphens')


def validate_founded_date(value):
    try:
        # Try parsing as YYYY-MM format
        date_obj = datetime.strptime(str(value), '%Y-%m')
        # Set day to 1 for month-year format
        return date_obj.date()
    except ValueError:
        try:
            # Try parsing as YYYY-MM-DD format for backward compatibility
            return datetime.strptime(str(value), '%Y-%m-%d').date()
        except ValueError:
            raise ValidationError('Date must be in YYYY-MM or YYYY-MM-DD format')


class BusinessProfile(BaseModel):

    class BusinessStage(models.TextChoices):
        SEED = 'seed', 'Seed'
        EARLY_STAGE = 'early_stage', 'Early Stage'
        GROWTH_STAGE = 'growth_stage', 'growth_stage'
        EXPANSION_STAGE = 'expansion_stage', 'expansion_stage'

    class UserProfileType(models.TextChoices):
        INVESTOR = 'investor', 'Investor'
        STARTUP = 'startup', 'Startup'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey('core.CustomUser', on_delete=models.CASCADE, related_name='owned_business_profiles')

    company_name = models.CharField(max_length=255)
    address = models.TextField()
    website = models.URLField(validators=[validate_website_domain])
    business_segment = models.CharField(
        max_length=20,
        choices=[(segment.value, segment.name) for segment in BusinessStage],
        default=BusinessStage.SEED.value
    )
    countries_operated = models.CharField(max_length=255)
    team_size = models.PositiveIntegerField()
    founded_date = models.DateField(validators=[validate_founded_date])
    user_profile_type = models.CharField(
        max_length=20,
        choices=[(profile.value, profile.name) for profile in UserProfileType],
        default=UserProfileType.STARTUP.value
    )

    # Encrypted lender API key returned by external lender service
    lender_api_key_encrypted = models.TextField(null=True, blank=True)
    
    # KYC/AML requirement for this business profile
    requires_kyc = models.BooleanField(
        default=True,
        verbose_name="Requires KYC",
        help_text="Whether this business profile needs KYC/AML verification. "
                  "Set automatically based on global settings at creation, but can be manually overridden."
    )
    
    # Analytics Dashboard access for this business profile
    analytics_dashboard_enabled = models.BooleanField(
        default=True,
        verbose_name="Enable Analytics Dashboard",
        help_text="Override global analytics dashboard settings for this customer. "
                  "Enable or disable analytics dashboard access for this specific customer."
    )

    def is_investor(self):
        """Check if business profile is an investor type"""
        return self.user_profile_type == self.UserProfileType.INVESTOR.value
        
    def is_startup(self):
        """Check if business profile is a startup type"""
        return self.user_profile_type == self.UserProfileType.STARTUP.value

    def __str__(self):
        return self.company_name
    
    def save(self, *args, **kwargs):
        """
        Override save to set requires_kyc and analytics_dashboard_enabled based on global settings for new instances.
        """
        # For new instances, set KYC requirement and analytics dashboard based on global settings
        if not self.pk:
            try:
                from core.utils.settings_helper import is_kyc_required, is_analytics_dashboard_enabled_globally
                self.requires_kyc = is_kyc_required()
                self.analytics_dashboard_enabled = is_analytics_dashboard_enabled_globally()
            except Exception as e:
                # If settings can't be loaded, default to True for both for safety
                import logging
                logger = logging.getLogger(__name__)
                logger.warning(f"Could not load global settings, using defaults: {str(e)}")
                self.requires_kyc = True
                self.analytics_dashboard_enabled = True
        
        super().save(*args, **kwargs)

    # Secure storage helpers for lender API key
    def set_lender_api_key(self, api_key: str) -> None:
        if not api_key:
            self.lender_api_key_encrypted = None
            return
        cipher_suite = Fernet(settings.ENCRYPTION_KEY.encode())
        encrypted_bytes = cipher_suite.encrypt(api_key.encode())
        self.lender_api_key_encrypted = encrypted_bytes.decode('utf-8')

    def get_lender_api_key(self):
        if not self.lender_api_key_encrypted:
            return None
        try:
            cipher_suite = Fernet(settings.ENCRYPTION_KEY.encode())
            decrypted = cipher_suite.decrypt(self.lender_api_key_encrypted.encode('utf-8')).decode('utf-8')
            return decrypted
        except Exception:
            return None
