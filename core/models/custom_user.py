from django.db import models
from django.contrib.auth.models import AbstractUser


class CustomUser(AbstractUser):

    class UserRoles(models.TextChoices):
        SUPER_ADMIN = 'superAdmin', 'Super Admin'
        ADMIN = 'admin', 'Admin'

    two_factor_enabled = models.BooleanField(default=False)
    nda_signed = models.BooleanField(default=False)
    is_onboarding_completed = models.BooleanField(default=False)
    role = models.CharField(
        max_length=20,
        choices=UserRoles.choices,
        default=UserRoles.ADMIN
    )

    # Remove groups and user_permissions fields
    groups = None
    user_permissions = None
    
    def __str__(self):
        return f"{self.first_name} {self.last_name if self.last_name else ''}"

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

