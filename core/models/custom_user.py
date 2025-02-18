import uuid
from django.db import models
from django.contrib.auth.models import AbstractUser


class CustomUser(AbstractUser):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    first_name = models.CharField(max_length=150)
    last_name = models.CharField(max_length=150)
    email = models.EmailField(unique=True)
    two_factor_enabled = models.BooleanField(default=False)
    nda_signed = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Remove groups and user_permissions fields
    groups = None
    user_permissions = None

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['first_name', 'last_name']

    class Meta:
        db_table = 'users'

    def __str__(self):
        return f"{self.first_name} {self.last_name}"

    def save(self, *args, **kwargs):
        self.username = self.email  # Set username to email for compatibility
        super().save(*args, **kwargs)

    @property
    def has_business_profile(self):
        """Check if user has completed step 1 (Business Profile)"""
        if not self.pk:  # If instance hasn't been saved yet
            return False
        return hasattr(self, 'business_profiles') and self.business_profiles.exists()

    @property
    def has_completed_kyc(self):
        """Check if user has completed step 3 (KYC/AML)"""
        if not self.pk:  # If instance hasn't been saved yet
            return False
        return (self.has_business_profile and 
                hasattr(self.business_profiles.first(), 'kyc_aml_profiles') and 
                self.business_profiles.first().kyc_aml_profiles.exists())

    def save(self, *args, **kwargs):
        """Override save to update is_onboarding_completed based on step completion"""
        # For new instances, just save with default values
        if not self.pk:
            self.is_onboarding_completed = False
            return super().save(*args, **kwargs)
        
        # For existing instances, check completion status
        self.is_onboarding_completed = bool(
            self.has_business_profile and 
            self.nda_signed and 
            self.has_completed_kyc
        )
        return super().save(*args, **kwargs)

    @property
    def current_onboarding_step(self):
        """Determine the current onboarding step based on completed data"""
        if not self.has_business_profile:
            return 'step_one'
        if not self.nda_signed:
            return 'step_two'
        if not self.has_completed_kyc:
            return 'step_three'
        return 'completed'

    @property
    def current_onboarding_url(self):
        """Returns the URL for the current onboarding step"""
        step_urls = {
            'step_one': 'onboarding_step_one',
            'step_two': 'onboarding_step_two',
            'step_three': 'onboarding_step_three',
            'completed': 'home'
        }
        return step_urls.get(self.current_onboarding_step, 'onboarding_step_one')

