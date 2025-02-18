from django.db import models
import uuid
from .base_model import BaseModel
from core.utils.file_validators import FileValidators

class KYC_AML(BaseModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    business_profile = models.ForeignKey(
        'BusinessProfile', 
        on_delete=models.CASCADE, 
        related_name='kyc_aml_profiles',
        null=False
    )
    registration_country_id = models.CharField(max_length=255, null=False, blank=False)
    registration_number = models.CharField(max_length=255, null=False, blank=False)
    registration_address = models.TextField(null=False, blank=False)
    
    registration_certificate = models.URLField(
        max_length=1000,
        null=False,
        blank=False,
        help_text="S3 URL for the registration certificate"
    )
    
    group_structure_file = models.URLField(
        max_length=1000,
        null=False,
        blank=False,
        help_text="S3 URL for the group structure file"
    )
    
    shareholder_file = models.URLField(
        max_length=1000,
        null=False,
        blank=False,
        help_text="S3 URL for the shareholder file"
    )

    @staticmethod
    def get_validators_for_field(field_name):
        """Get validators for a specific field"""
        return FileValidators.get_validator_for_field(field_name)

    def __str__(self):
        return f"KYC/AML Profile for {self.business_profile.company_name}"
