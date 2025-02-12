from django.db import models
import uuid
from .base_model import BaseModel
from django.core.validators import FileExtensionValidator, EmailValidator, RegexValidator
from core.utils.validators import validate_file_size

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
    shareholder_picture = models.ImageField(
        upload_to='shareholder/picture',
        validators=[validate_file_size],
        null=False,
        blank=False
    )
    shareholder_email = models.EmailField(
        validators=[EmailValidator()],
        null=False,
        blank=False
    )
    shareholder_address_proof = models.FileField(
        upload_to='shareholder/address_proof/',
        validators=[
            FileExtensionValidator(allowed_extensions=['pdf', 'jpg', 'jpeg', 'png']),
            validate_file_size
        ],
        null=False,
        blank=False
    )

    def __str__(self):
        return f"Shareholder {self.shareholder_name} for {self.kyc_id.business_profile.company_name}"
