from django.db import models
import uuid
from .base_model import BaseModel

class DocumentFolderAccess(BaseModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    folder_id = models.ForeignKey('Folder', on_delete=models.CASCADE, related_name='access_controls', null=True, blank=True)
    document_id = models.ForeignKey('Document', on_delete=models.CASCADE, related_name='access_controls', null=True, blank=True)
    user_id = models.UUIDField()
    document_owner_id = models.UUIDField()
    owner_business_id = models.UUIDField()
    can_download = models.BooleanField(default=False)
    can_print = models.BooleanField(default=False)
    dynamic_watermark = models.BooleanField(default=False)
    can_view = models.BooleanField(default=False)
    can_edit = models.BooleanField(default=False)

    def __str__(self):
        if self.folder_id and self.document_id:
            return f"Access for {self.user_id} on {self.document_id.document_original_name} in folder {self.folder_id.name}"
        elif self.folder_id:
            return f"Access for {self.user_id} on all documents in folder {self.folder_id.name}"
        elif self.document_id:
            return f"Access for {self.user_id} on document {self.document_id.document_original_name}"
        else:
            return f"Access for {self.user_id} on all documents"