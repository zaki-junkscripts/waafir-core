import uuid
from django.db import models
from .base_model import BaseModel
from .custom_user import CustomUser


class DocumentVersion(BaseModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(
        'core.Document',  # Use string reference to avoid circular import
        on_delete=models.CASCADE,
        related_name='versions'
    )
    uploaded_by = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='uploaded_versions'
    )
    version_number = models.PositiveIntegerField()
    document_path = models.CharField(max_length=1024)
    upload_timestamp = models.DateTimeField(auto_now_add=True)
    change_description = models.TextField(null=True, blank=True)

    class Meta:
        db_table = 'document_versions'
        unique_together = ('document', 'version_number')
        ordering = ['-version_number']

    def __str__(self):
        return f"{self.document.document_name} - v{self.version_number}"

    def save(self, *args, **kwargs):
        # If this is a new version (no ID yet), auto-increment version number
        if not self.pk and not self.version_number:
            latest_version = self.document.versions.order_by('-version_number').first()
            self.version_number = (latest_version.version_number + 1) if latest_version else 1
        
        super().save(*args, **kwargs)
        
        # Update the document's latest_version reference
        if self.document.latest_version_id != self.id:
            self.document.latest_version = self
            self.document.save(update_fields=['latest_version']) 