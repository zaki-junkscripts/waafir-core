import uuid
from django.db import models
from .base_model import BaseModel
from .custom_user import CustomUser
from .document import Document


class DocumentAccess(BaseModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(
        Document,
        on_delete=models.CASCADE,
        related_name='access_permissions'
    )
    access_granted_user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='document_access',
        null=True,  # Allow null for pending invitations
        blank=True
    )
    # New fields for invitation system
    granted_by = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='granted_access',
        null=True,  # Make nullable
        blank=True
    )
    email = models.EmailField(null=True, blank=True)  # Make nullable
    invitation_token = models.CharField(max_length=255, null=True, blank=True)
    invitation_accepted = models.BooleanField(default=False)
    
    # Existing permission fields
    can_download = models.BooleanField(default=False)
    can_print = models.BooleanField(default=False)
    can_view = models.BooleanField(default=True)
    can_edit = models.BooleanField(default=False)
    can_share = models.BooleanField(default=False)
    can_screenshot = models.BooleanField(default=False)

    class Meta:
        db_table = 'document_access'
        unique_together = ('document', 'email')  # Changed from user to email

    def __str__(self):
        return f"Access for {self.email} on {self.document}"

    @classmethod
    def grant_owner_access(cls, document):
        """
        Automatically grant full access permissions to the document owner.
        This should be called when a document is created.
        """
        return cls.objects.create(
            document=document,
            access_granted_user=document.owner,
            granted_by=document.owner,
            email=document.owner.email,
            invitation_accepted=True,
            can_download=True,
            can_print=True,
            can_view=True,
            can_edit=True,
            can_share=True,
            can_screenshot=True
        ) 