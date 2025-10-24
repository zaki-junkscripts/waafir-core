import uuid
from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils import timezone
import logging

logger = logging.getLogger(__name__)

class CustomUser(AbstractUser):

    two_factor_enabled = models.BooleanField(default=False)
    nda_signed = models.BooleanField(default=False, verbose_name="NDA signed")
    nda_signed_date = models.DateTimeField(null=True, blank=True, verbose_name="NDA signed date")
    is_onboarding_completed = models.BooleanField(
        default=False,
        verbose_name="Onboarding completed"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    profile_picture = models.ImageField(upload_to='profile_pictures/', null=True, blank=True)
    phone_number = models.CharField(max_length=20, blank=True, null=True)
    bio = models.TextField(blank=True, null=True)

    # # Remove groups and user_permissions fields
    # groups = None
    # user_permissions = None

    def __str__(self):
        return f"{self.first_name} {self.last_name}"

    def get_profile_picture_url(self):
        """Returns profile picture URL or default avatar if none exists"""
        if self.profile_picture and self.profile_picture.url:
            return self.profile_picture.url
        return '/static/assets/images/avatars/default_avatar.png'

    @property
    def has_business_profile(self):
        """Check if user has completed step 1 (Business Profile)"""
        if not self.pk:  # If instance hasn't been saved yet
            return False
        return self.user_business_profiles.exists()

    @property
    def has_completed_kyc(self):
        """Check if user has completed KYC/AML for their active business profile"""
        if not self.pk:  # If instance hasn't been saved yet
            return False
        user_business_profile = self.user_business_profiles.select_related('business_profile').first()
        if not user_business_profile:
            return False
        return hasattr(user_business_profile.business_profile, 'kyc_aml_profiles') and user_business_profile.business_profile.kyc_aml_profiles.exists()

    def requires_kyc_for_business_profile(self, business_profile):
        """Check if KYC is required for a specific business profile"""
        if not business_profile:
            return False
        return business_profile.requires_kyc

    def has_completed_kyc_for_business_profile(self, business_profile):
        """Check if user has completed KYC for a specific business profile"""
        if not business_profile:
            return False
        return hasattr(business_profile, 'kyc_aml_profiles') and business_profile.kyc_aml_profiles.exists()

    def get_profile_completion_percentage_for_business_profile(self, business_profile):
        """Calculate profile completion percentage for a specific business profile"""
        completed_items = 0
        
        # Check if KYC is required for this specific business profile
        kyc_required = business_profile.requires_kyc if business_profile else True
        
        if kyc_required:
            # When KYC is required: Business profile (33%) + NDA (33%) + KYC (34%) = 100%
            total_items = 3
            if self.has_business_profile:
                completed_items += 1
            if self.nda_signed:
                completed_items += 1
            if self.has_completed_kyc_for_business_profile(business_profile):
                completed_items += 1
        else:
            # When KYC is not required: Business profile (50%) + NDA (50%) = 100%
            total_items = 2
            if self.has_business_profile:
                completed_items += 1
            if self.nda_signed:
                completed_items += 1
            
        return int((completed_items / total_items) * 100)
    
    @property
    def profile_completion_percentage(self):
        """Calculate profile completion percentage based on first business profile (legacy)"""
        # This is kept for backward compatibility
        user_business_profile = self.user_business_profiles.select_related('business_profile').first()
        if user_business_profile:
            return self.get_profile_completion_percentage_for_business_profile(user_business_profile.business_profile)
        return 0

    def update_onboarding_status(self):
        """Update onboarding completion status"""
        was_completed = self.is_onboarding_completed
        # Only require business profile and NDA for onboarding completion
        self.is_onboarding_completed = bool(
            self.has_business_profile and 
            self.nda_signed
        )
        if self.is_onboarding_completed != was_completed:
            self.save(update_fields=['is_onboarding_completed', 'updated_at'])
        return self.is_onboarding_completed

    def save(self, *args, **kwargs):
        """Override save to update username and onboarding status"""
        # Set username to email for compatibility
        self.username = self.email

        # For new instances, set onboarding status
        if not self.pk:
            self.is_onboarding_completed = False

        # Check if NDA was just signed (changed from False to True)
        if self.pk:
            try:
                old_instance = CustomUser.objects.get(pk=self.pk)
                if not old_instance.nda_signed and self.nda_signed and not self.nda_signed_date:
                    self.nda_signed_date = timezone.now()
            except CustomUser.DoesNotExist:
                pass

        # Only update onboarding status if we're not already updating it
        update_fields = kwargs.get('update_fields', None)
        is_admin_save = getattr(self, '_admin_save', False)

        if not is_admin_save and (update_fields is None or 'is_onboarding_completed' not in update_fields):
            # Only require business profile and NDA for onboarding completion
            self.is_onboarding_completed = bool(
                self.has_business_profile and 
                self.nda_signed
            )
        return super().save(*args, **kwargs)

    @property
    def current_onboarding_step(self):
        """Determine the current onboarding step based on completed data"""
        if not self.has_business_profile:
            return 'step_one'
        if not self.nda_signed:
            return 'step_two'
        # If mandatory steps are completed, onboarding is done
        if not self.is_onboarding_completed:
            self.update_onboarding_status()
        return 'completed'

    @property
    def nda_status(self):
        """Returns NDA status for template compatibility"""
        if self.nda_signed:
            return 'signed'
        else:
            return 'not-signed'

    @property
    def current_onboarding_url(self):
        """Returns the URL for the current onboarding step"""
        step_urls = {
            'step_one': 'onboarding_step_one',
            'step_two': 'onboarding_step_two',
            'step_three': 'onboarding_step_three',  # Keep this for profile updates
            'completed': 'dashboard'
        }
        return step_urls.get(self.current_onboarding_step, 'onboarding_step_one')

    def get_initials(self):
        """
        Returns the user's initials based on their first and last name.
        If no name is available, returns the first two letters of their email.
        """
        try:
            if self.first_name and self.last_name and len(self.first_name) > 0 and len(self.last_name) > 0:
                return f"{self.first_name[0]}{self.last_name[0]}".upper()
            elif self.first_name and len(self.first_name) > 0:
                return self.first_name[0].upper()
            elif self.last_name and len(self.last_name) > 0:
                return self.last_name[0].upper()
            elif self.email and len(self.email) > 0:
                # If no name is available, use the first two characters of the email
                return self.email[:min(2, len(self.email))].upper()
            else:
                # Fallback if no identifiable information is available
                return "??"
        except Exception as e:
            logger.error(f"Error generating user initials: {str(e)}")
            return "??"
