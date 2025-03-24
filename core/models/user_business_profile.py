from django.db import models
from .base_model import BaseModel
import uuid

class UserBusinessProfile(BaseModel):
    class UserRole(models.TextChoices):
        """
        Defines user roles and their permissions within a business profile:
        
        - OWNER: Full administrative control of the business profile
        - ADMIN: Administrative privileges within the business 
        - EDITOR: Can view, upload, and update versions of files in dataroom. 
                 Can link and unlink files in transactions, but cannot modify transaction attributes.
        - VIEWER: Read-only access to dataroom and transactions. Can only view documents.
        """
        OWNER = 'owner', 'Owner'
        ADMIN = 'admin', 'Admin'
        EDITOR = 'editor', 'Editor'
        VIEWER = 'viewer', 'Viewer'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey('core.CustomUser', on_delete=models.CASCADE, related_name='user_business_profiles')
    business_profile = models.ForeignKey('core.BusinessProfile', on_delete=models.CASCADE, related_name='user_profiles')
    role = models.CharField(
        max_length=20,
        choices=UserRole.choices,
        default=UserRole.VIEWER
    )

    class Meta:
        unique_together = ('user', 'business_profile')
        db_table = 'user_business_profiles'

    def __str__(self):
        return f"{self.user.email} - {self.business_profile.company_name} ({self.role})" 