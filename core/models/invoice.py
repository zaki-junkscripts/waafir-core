from django.db import models
import uuid
from .base_model import BaseModel
from django.core.validators import EmailValidator, RegexValidator

class Invoice(BaseModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kyc_id = models.OneToOneField('KYC_AML', on_delete=models.CASCADE, related_name='invoice_contact')
    contact_name = models.CharField(max_length=255, null=False, blank=False)
    contact_email = models.EmailField(
        validators=[EmailValidator()],
        null=False,
        blank=False
    )
    contact_phone = models.CharField(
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

    def __str__(self):
        return f"Invoice Contact for {self.kyc_id.business_profile.company_name}"
