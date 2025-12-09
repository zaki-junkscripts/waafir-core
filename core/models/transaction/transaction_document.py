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
    display_name = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        help_text="AI-suggested display name for this document in the transaction"
    )
    # AI-suggested path for organizing documents in the transaction
    # This allows documents to be displayed in an AI-recommended structure
    # rather than their actual dataroom location
    suggested_path = models.CharField(max_length=500, blank=True, null=True, help_text="AI-suggested folder path for this document in the transaction")

    class Meta:
        ordering = ['-version']
        unique_together = ('transaction', 'document')  # Ensure each document appears only once per transaction

    def __str__(self):
        return f"Document {self.document.document_name} - Version {self.version}"
    
    def update_version(self, new_version_number):
        """
        Update the version of this transaction document and adjust is_latest accordingly.
        
        Args:
            new_version_number (int): The new version number to set
        
        Returns:
            bool: True if update was successful, False if version doesn't exist
        """
        # Validate that the version exists
        if not self.document.versions.filter(version_number=new_version_number).exists():
            return False
        
        # Update the version
        self.version = new_version_number
        
        # For transaction documents, is_latest should always be True since there's only one version
        # per document per transaction. The is_latest field indicates this is the active version
        # in this transaction, not whether it's the document's latest version overall.
        self.is_latest = True
        
        self.save()
        return True
    
    @property
    def document_version_object(self):
        """Get the DocumentVersion object for the current version"""
        return self.document.versions.filter(version_number=self.version).first()
    
    @property 
    def is_using_latest_document_version(self):
        """Check if this transaction document is using the latest version of the document"""
        if not self.document.latest_version:
            return True  # If no latest version, assume we're using the right one
        return self.version == self.document.latest_version.version_number
    
    @property
    def is_using_document_latest_version(self):
        """Alias for is_using_latest_document_version for consistency"""
        return self.is_using_latest_document_version 

    @property
    def effective_display_name(self):
        """Use display_name when provided, otherwise fall back to the document name."""
        return self.display_name or getattr(self.document, "document_name", "")