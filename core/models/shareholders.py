from django.db import models
import uuid
from .base_model import BaseModel
from django.core.validators import EmailValidator, RegexValidator
from core.utils.file_validators import FileValidators

class Shareholders(BaseModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kyc_id = models.ForeignKey('KYC_AML', on_delete=models.CASCADE, related_name='kyc_shareholders')
    shareholder_name = models.CharField(max_length=255, null=False, blank=False)
    shareholder_phone = models.CharField(
        max_length=20,
        validators=[
            RegexValidator(
                regex=r'^\+?1?\d{9,15}$',
                message="Phone number must be entered in the format: '+999999999'. Up to 15 digits allowed."
            )
        ],
        null=False,
        blank=False
    )
    shareholder_picture = models.URLField(
        max_length=1000,
        null=False,
        blank=False,
        help_text="S3 URL for the shareholder picture"
    )
    shareholder_email = models.EmailField(
        validators=[EmailValidator()],
        null=False,
        blank=False
    )
    shareholder_address_proof = models.URLField(
        max_length=1000,
        null=False,
        blank=False,
        help_text="S3 URL for the shareholder address proof"
    )

    @staticmethod
    def get_validators_for_field(field_name):
        """Get validators for a specific field"""
        return FileValidators.get_validator_for_field(field_name)

    def __str__(self):
        return f"Shareholder {self.shareholder_name} for {self.kyc_id.business_profile.company_name}"
