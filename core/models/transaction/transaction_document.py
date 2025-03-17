from django.db import models
from django.utils import timezone
from django.conf import settings
from ..base_model import BaseModel
from .transaction import Transaction

class TransactionDocument(BaseModel):
    transaction = models.ForeignKey(Transaction, on_delete=models.CASCADE, related_name='documents')
    document = models.ForeignKey('core.Document', on_delete=models.CASCADE, related_name='transaction_documents')
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    uploaded_at = models.DateTimeField(default=timezone.now)
    version = models.PositiveIntegerField()
    is_latest = models.BooleanField(default=True)

    class Meta:
        ordering = ['-version']

    def __str__(self):
        return f"Document {self.document.document_name} - Version {self.version}" 