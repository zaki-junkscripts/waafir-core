import uuid
from django.db import models
from .base_model import BaseModel
from .custom_user import CustomUser
from .document import Document
from .transaction.transaction import Transaction

class DocumentVersionRequest(BaseModel):
    """Model to track requests for new versions of documents from investors"""
    
    STATUS_CHOICES = (
        ('PENDING', 'Pending'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
        ('COMPLETED', 'Completed'),
    )
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(
        Document,
        on_delete=models.CASCADE,
        related_name='version_requests'
    )
    requested_by = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='document_version_requests'
    )
    transaction = models.ForeignKey(
        Transaction,
        on_delete=models.CASCADE,
        related_name='document_version_requests',
        null=True,
        blank=True
    )
    request_reason = models.TextField()
    additional_notes = models.TextField(blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')
    approved_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        related_name='approved_version_requests',
        null=True,
        blank=True
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        related_name='rejected_version_requests',
        null=True,
        blank=True
    )
    rejected_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True, null=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    new_version = models.ForeignKey(
        'DocumentVersion',
        on_delete=models.SET_NULL,
        related_name='fulfilling_request',
        null=True,
        blank=True
    )

    class Meta:
        db_table = 'document_version_requests'
        ordering = ['-created_at']
        
    def __str__(self):
        return f"Version request for {self.document.document_name} by {self.requested_by.email}" 