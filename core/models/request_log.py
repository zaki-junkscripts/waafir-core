import uuid

from django.conf import settings
from django.db import models

from .base_model import BaseModel


def _default_dict():
    return {}


class RequestLog(BaseModel):
    class Direction(models.TextChoices):
        INBOUND = "inbound", "Inbound"
        RAG_OUTBOUND = "rag_outbound", "RAG Outbound"

    request_id = models.UUIDField(
        default=uuid.uuid4,
        editable=False,
        db_index=True,
    )
    correlation_id = models.UUIDField(blank=True, null=True, db_index=True)
    direction = models.CharField(max_length=32, choices=Direction.choices)

    # HTTP request/response metadata
    method = models.CharField(max_length=16, blank=True)
    path = models.CharField(max_length=512, blank=True)
    status_code = models.IntegerField(blank=True, null=True)
    duration_ms = models.FloatField(blank=True, null=True)
    ip_address = models.CharField(max_length=64, blank=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
    )
    query_params = models.JSONField(default=_default_dict, blank=True)
    headers = models.JSONField(default=_default_dict, blank=True)
    body_preview = models.TextField(blank=True)
    response_preview = models.TextField(blank=True)

    # RAG-specific metadata
    rag_url = models.CharField(max_length=512, blank=True)
    rag_payload_preview = models.TextField(blank=True)
    rag_response_preview = models.TextField(blank=True)
    rag_status_code = models.IntegerField(blank=True, null=True)

    error_message = models.TextField(blank=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.direction} {self.method} {self.path} ({self.status_code})"

