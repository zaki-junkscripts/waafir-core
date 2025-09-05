import uuid
from django.db import models
from .base_model import BaseModel
from .custom_user import CustomUser
from .document import Document


class Sharelink(BaseModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(
        Document,
        on_delete=models.CASCADE,
        related_name='sharelinks'
    )
    generated_by = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='generated_sharelinks'
    )
    link_token = models.CharField(max_length=255, unique=True)
    password_protected = models.BooleanField(default=False)
    password_hash = models.CharField(max_length=255, null=True, blank=True)
    expiration_date = models.DateTimeField(null=True, blank=True)
    allow_download = models.BooleanField(default=False)
    watermark_text = models.CharField(max_length=255, null=True, blank=True)

    class Meta:
        db_table = 'sharelinks'

    def __str__(self):
        return f"Share link for {self.document} by {self.generated_by}" 