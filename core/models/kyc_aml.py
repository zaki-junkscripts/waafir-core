from django.db import models
import uuid
from .base_model import BaseModel

class KYC_AML(BaseModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    business_profile = models.ForeignKey('BusinessProfile', on_delete=models.CASCADE, related_name='kyc_aml_profiles')
    registration_country_id = models.CharField(max_length=255)
    registration_number = models.CharField(max_length=255)
    registration_address = models.TextField()
    group_structure_file = models.FileField(upload_to='kyc_aml/group_structure_files/')
    shareholder_file = models.FileField(upload_to='kyc_aml/shareholder_files/')

    def __str__(self):
        return f"KYC/AML Profile for {self.business_profile.company_name}"
