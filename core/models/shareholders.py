from django.db import models
import uuid
from .base_model import BaseModel

class Shareholders(BaseModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kyc_id = models.ForeignKey('KYC_AML', on_delete=models.CASCADE, related_name='kyc_shareholders')
    shareholder_name = models.CharField(max_length=255)
    shareholder_picture = models.ImageField(upload_to='shareholder/picture')
    shareholder_email = models.EmailField()
    shareholder_address_proof = models.FileField(upload_to='shareholder/address_proof/')

    def __str__(self):
        return f"Shareholder {self.shareholder_name} for {self.kyc_id.business_profile.company_name}"
