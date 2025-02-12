from django.db import models
import uuid
from .base_model import BaseModel
from django.core.validators import FileExtensionValidator
from core.utils.validators import validate_file_size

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
    
    registration_certificate = models.FileField(
        upload_to='kyc_aml/registration_certificates/',
        validators=[
            FileExtensionValidator(allowed_extensions=['pdf', 'jpg', 'jpeg', 'png']),
            validate_file_size
        ],
        null=False,
        blank=False
    )
    
    group_structure_file = models.FileField(
        upload_to='kyc_aml/group_structure_files/',
        validators=[
            FileExtensionValidator(allowed_extensions=['pdf']),
            validate_file_size
        ],
        null=False,
        blank=False
    )
    
    shareholder_file = models.FileField(
        upload_to='kyc_aml/shareholder_files/',
        validators=[
            FileExtensionValidator(allowed_extensions=['pdf', 'doc', 'docx', 'xls', 'xlsx']),
            validate_file_size
        ],
        null=False,
        blank=False
    )

    def __str__(self):
        return f"KYC/AML Profile for {self.business_profile.company_name}"
