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
        related_name='document_access'
    )
    can_download = models.BooleanField(default=False)
    can_print = models.BooleanField(default=False)
    can_view = models.BooleanField(default=True)
    can_edit = models.BooleanField(default=False)
    can_screenshot = models.BooleanField(default=False)

    class Meta:
        db_table = 'document_access'
        unique_together = ('document', 'access_granted_user')

    def __str__(self):
        return f"Access for {self.access_granted_user} on {self.document}" 