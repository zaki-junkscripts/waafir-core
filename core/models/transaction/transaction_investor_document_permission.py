import uuid
from django.db import models
from django.conf import settings
from django.core.exceptions import ValidationError
from ..base_model import BaseModel


class TransactionInvestorDocumentPermission(BaseModel):
    """
    Granular download permissions for specific documents/folders per investor in transactions.
    
    This model allows setting specific download permissions for investors on individual documents
    or folders, overriding the default transaction-level permissions from TransactionAccess.
    """
    
    # Core relationships
    transaction = models.ForeignKey(
        'Transaction', 
        on_delete=models.CASCADE, 
        related_name='investor_document_permissions',
        help_text="The transaction this permission applies to"
    )
    investor_access = models.ForeignKey(
        'TransactionAccess', 
        on_delete=models.CASCADE, 
        related_name='document_permissions',
        help_text="The investor's transaction access record"
    )
    document = models.ForeignKey(
        'core.Document', 
        on_delete=models.CASCADE, 
        related_name='transaction_investor_permissions',
        help_text="The document or folder this permission applies to"
    )
    
    # Download permission override (None = inherit from transaction level)
    can_download_override = models.BooleanField(
        null=True, 
        blank=True, 
        default=None,
        help_text="Override download permission for this document. None means inherit from transaction."
    )
    
    # Audit fields
    set_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, 
        on_delete=models.CASCADE,
        help_text="User who set these permissions"
    )
    set_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'core_transaction_investor_document_permission'
        verbose_name = 'Transaction Investor Document Permission'
        verbose_name_plural = 'Transaction Investor Document Permissions'
        unique_together = ('transaction', 'investor_access', 'document')
        indexes = [
            # For bulk permission lookups by transaction and investor
            models.Index(
                fields=['transaction', 'investor_access'], 
                name='core_tidp_txn_inv_idx'
            ),
            # For hierarchy operations by transaction and document
            models.Index(
                fields=['transaction', 'document'], 
                name='core_tidp_txn_doc_idx'
            ),
            # For finding permissions by document across transactions
            models.Index(
                fields=['document', 'investor_access'], 
                name='core_tidp_doc_inv_idx'
            ),
        ]

    def __str__(self):
        return f"Download Permission: {self.investor_access.investor.company_name} -> {self.document.document_name} in {self.transaction}"

    def clean(self):
        """Validate that the document is actually part of this transaction and other constraints"""
        # Import here to avoid circular imports
        from .transaction_document import TransactionDocument
        
        # Check if document is in the transaction
        if not TransactionDocument.objects.filter(
            transaction=self.transaction,
            document=self.document
        ).exists():
            raise ValidationError(
                f"Document '{self.document.document_name}' is not part of transaction '{self.transaction}'"
            )
        
        # Check if investor has access to this transaction
        if self.investor_access.transaction != self.transaction:
            raise ValidationError(
                "Investor access must be for the same transaction as the permission"
            )

    def save(self, *args, **kwargs):
        # Run validation
        self.clean()
        
        # If no override is set, delete this record instead
        if self.can_download_override is None:
            if self.pk:  # Existing record - delete it
                self.delete()
                return
            else:  # New record with no override - don't save
                return
        
        super().save(*args, **kwargs)
    
    def get_effective_download_permission(self):
        """Get the effective download permission for this document"""
        if self.can_download_override is not None:
            return self.can_download_override
        return self.investor_access.can_download
    
    @classmethod
    def get_or_create_for_document(cls, transaction, investor_access, document, can_download=None, set_by=None):
        """
        Get or create a permission record for a specific document.
        Useful for setting permissions programmatically.
        """
        defaults = {
            'set_by': set_by,
            'can_download_override': can_download
        }
        
        permission, created = cls.objects.get_or_create(
            transaction=transaction,
            investor_access=investor_access,
            document=document,
            defaults=defaults
        )
        
        if not created and can_download is not None:
            # Update existing record
            permission.can_download_override = can_download
            permission.set_by = set_by
            permission.save()
        
        return permission, created
    
    @classmethod
    def bulk_set_download_permissions(cls, transaction, investor_access, document_permissions_dict, set_by=None):
        """
        Bulk set download permissions for multiple documents.
        
        Args:
            transaction: Transaction instance
            investor_access: TransactionAccess instance
            document_permissions_dict: Dict mapping document_id to can_download boolean
            set_by: User setting the permissions
        """
        # Get existing permission records
        existing_permissions = cls.objects.filter(
            transaction=transaction,
            investor_access=investor_access
        ).in_bulk(field_name='document_id')
        
        # Prepare records for bulk operations
        records_to_create = []
        records_to_update = []
        records_to_delete = []
        
        for doc_id, can_download in document_permissions_dict.items():
            if doc_id in existing_permissions:
                perm = existing_permissions[doc_id]
                if can_download is None:
                    # No override needed - mark for deletion
                    records_to_delete.append(perm.id)
                else:
                    # Update existing record
                    perm.can_download_override = can_download
                    perm.set_by = set_by
                    records_to_update.append(perm)
            else:
                # Create new record only if override is needed
                if can_download is not None:
                    records_to_create.append(cls(
                        transaction=transaction,
                        investor_access=investor_access,
                        document_id=doc_id,
                        can_download_override=can_download,
                        set_by=set_by
                    ))
        
        # Perform bulk operations
        if records_to_create:
            cls.objects.bulk_create(records_to_create, ignore_conflicts=True)
        
        if records_to_update:
            cls.objects.bulk_update(
                records_to_update, 
                ['can_download_override', 'set_by', 'set_at']
            )
        
        if records_to_delete:
            cls.objects.filter(id__in=records_to_delete).delete() 