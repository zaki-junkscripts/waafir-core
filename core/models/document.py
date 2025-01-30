from django.db import models
import uuid
from .base_model import BaseModel

class Document(BaseModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    business_profile_id = models.ForeignKey('BusinessProfile', on_delete=models.CASCADE, related_name='documents')
    document_original_name = models.CharField(max_length=255)
    document_unique_name = models.CharField(max_length=255, unique=True)
    folder_id = models.ForeignKey('Folder', on_delete=models.CASCADE, related_name='documents', null=True, blank=True)
    owner_id = models.UUIDField()
    document_file = models.FileField(upload_to='documents/%Y/%m/%d/', null=False, blank=False)
    document_type = models.CharField(max_length=50)
    is_favorite = models.BooleanField(default=False)
    document_size = models.PositiveIntegerField()
    uploaded_at = models.DateTimeField()

    def __str__(self):
        return self.document_original_name
    
    def save(self, *args, **kwargs):
        if self.document_file:
            self.document_size = self.document_file.size
        super().save(*args, **kwargs)
