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
    archived = models.BooleanField(default=False)  # New field to indicate if version is archived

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
        # Always use the latest unarchived version if available
        if not self.archived:
            # If this version is not archived and it's the highest version number
            # or the current latest_version is archived, make this the latest_version
            is_highest_version = not self.document.versions.filter(
                version_number__gt=self.version_number
            ).exists()
            
            current_latest_is_archived = (
                self.document.latest_version and 
                self.document.latest_version.archived
            )
            
            if is_highest_version or current_latest_is_archived or self.document.latest_version_id != self.id:
                # Find the latest unarchived version
                latest_unarchived = self.document.versions.filter(
                    archived=False
                ).order_by('-version_number').first()
                
                if latest_unarchived:
                    self.document.latest_version = latest_unarchived
                    self.document.save(update_fields=['latest_version'])
        elif self.document.latest_version_id == self.id:
            # If this version is being archived and it's currently the latest_version,
            # we need to find a new latest_version among unarchived versions
            latest_unarchived = self.document.versions.filter(
                archived=False
            ).order_by('-version_number').first()
            
            if latest_unarchived:
                self.document.latest_version = latest_unarchived
                self.document.save(update_fields=['latest_version']) 