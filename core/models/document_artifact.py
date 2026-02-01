import uuid
from django.db import models
from .base_model import BaseModel


class DocumentArtifact(BaseModel):
    class ArtifactType(models.TextChoices):
        SUMMARY = 'summary', 'Summary'
        TRANSLATION = 'translation', 'Translation'
        METADATA = 'metadata', 'Metadata'  # Full document metadata (summary, highlights, folder, language)

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        PROCESSING = 'processing', 'Processing'
        COMPLETED = 'completed', 'Completed'
        FAILED = 'failed', 'Failed'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document_version = models.ForeignKey(
        'core.DocumentVersion', on_delete=models.CASCADE, related_name='artifacts'
    )
    artifact_type = models.CharField(max_length=32, choices=ArtifactType.choices)
    language = models.CharField(max_length=10, default='en')
    title = models.CharField(max_length=255, blank=True, null=True)
    text = models.TextField(blank=True, null=True)  # For METADATA: stores the summary
    s3_key = models.CharField(max_length=1024, blank=True, null=True)
    
    # New fields for metadata extraction
    status = models.CharField(
        max_length=20, 
        choices=Status.choices, 
        default=Status.COMPLETED
    )
    highlights = models.JSONField(blank=True, null=True)  # List of key highlights
    rename_suggestion = models.JSONField(blank=True, null=True)  # {"suggested_name": "...", "reason": "..."}
    suggested_folder = models.CharField(max_length=255, blank=True, null=True)
    detected_language = models.CharField(max_length=50, blank=True, null=True)  # e.g., "English", "Spanish"
    error_message = models.TextField(blank=True, null=True)

    class Meta:
        db_table = 'document_artifacts'
        indexes = [
            models.Index(fields=['artifact_type', 'language']),
            models.Index(fields=['document_version', 'artifact_type', 'language']),
            models.Index(fields=['status']),
        ]

