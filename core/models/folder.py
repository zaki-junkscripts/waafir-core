from django.db import models
import uuid
from .base_model import BaseModel

class Folder(BaseModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255)
    business_profile_id = models.ForeignKey('BusinessProfile', on_delete=models.CASCADE, related_name='folders')
    owner_id = models.UUIDField()
    parent_id = models.ForeignKey('self', null=True, blank=True, on_delete=models.CASCADE, related_name='subfolders')
    is_favorite = models.BooleanField(default=False)

    def __str__(self):
        return self.name
