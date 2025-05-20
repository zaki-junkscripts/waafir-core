from django.db import models
import uuid
from .base_model import BaseModel
from django.core.exceptions import ValidationError
from datetime import datetime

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
    website = models.URLField()
    business_segment = models.CharField(
        max_length=20,
        choices=[(segment.value, segment.name) for segment in BusinessStage],
        default=BusinessStage.SEED.value
    )
    countries_operated = models.CharField(max_length=255)
    team_size = models.PositiveIntegerField()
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

    founded_date = models.DateField(validators=[validate_founded_date])
    user_profile_type = models.CharField(
        max_length=20,
        choices=[(profile.value, profile.name) for profile in UserProfileType],
        default=UserProfileType.STARTUP.value
    )

    def is_investor(self):
        """Check if business profile is an investor type"""
        return self.user_profile_type == self.UserProfileType.INVESTOR.value
        
    def is_startup(self):
        """Check if business profile is a startup type"""
        return self.user_profile_type == self.UserProfileType.STARTUP.value

    def __str__(self):
        return self.company_name
