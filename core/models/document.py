import uuid
from django.db import models
from .base_model import BaseModel
from .custom_user import CustomUser
from .dataroom import Dataroom


class Document(BaseModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    dataroom = models.ForeignKey(
        Dataroom,
        on_delete=models.CASCADE,
        related_name='documents'
    )
    owner = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='owned_documents'
    )
    document_name = models.CharField(max_length=255)
    is_folder = models.BooleanField(default=False)
    latest_version = models.ForeignKey(
        'core.DocumentVersion',  # Use string reference to avoid circular import
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='+'
    )
    document_path = models.CharField(max_length=1024)
    document_type = models.CharField(max_length=50)
    size = models.BigIntegerField(null=True, blank=True)
    restricted_access = models.BooleanField(default=False)
    encrypted = models.BooleanField(default=False)
    watermark_enabled = models.BooleanField(default=False)

    class Meta:
        db_table = 'documents'

    def __str__(self):
        return self.document_name

    @property
    def current_version(self):
        """Returns the current version number of the document"""
        return self.latest_version.version_number if self.latest_version else 0

    @property
    def version_count(self):
        """Returns the total number of versions for this document"""
        return self.versions.count()

    def save(self, *args, **kwargs):
        if self.document_file:
            self.document_size = self.document_file.size
        super().save(*args, **kwargs)
