from django.db import models
import uuid
from .base_model import BaseModel

class Invoice(BaseModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kyc_id = models.ForeignKey('KYC_AML', on_delete=models.CASCADE, related_name='invoices')
    name = models.CharField(max_length=255)
    email = models.EmailField()
    phone = models.CharField(max_length=20)

    def __str__(self):
        return f"Invoice for {self.kyc_id.business_profile.company_name} - {self.name}"
