import uuid
from django.db import models
from .base_model import BaseModel


class DocumentArtifact(BaseModel):
    class ArtifactType(models.TextChoices):
        SUMMARY = 'summary', 'Summary'
        TRANSLATION = 'translation', 'Translation'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document_version = models.ForeignKey(
        'core.DocumentVersion', on_delete=models.CASCADE, related_name='artifacts'
    )
    artifact_type = models.CharField(max_length=32, choices=ArtifactType.choices)
    language = models.CharField(max_length=10, default='en')
    title = models.CharField(max_length=255, blank=True, null=True)
    text = models.TextField(blank=True, null=True)
    s3_key = models.CharField(max_length=1024, blank=True, null=True)

    class Meta:
        db_table = 'document_artifacts'
        indexes = [
            models.Index(fields=['artifact_type', 'language']),
            models.Index(fields=['document_version', 'artifact_type', 'language']),
        ]


