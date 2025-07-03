import uuid
from django.db import models
from django.conf import settings
from django.core.exceptions import ValidationError
from ..base_model import BaseModel


class TransactionInvestorDocumentPermission(BaseModel):
    """
    Granular permissions for specific documents/folders per investor in transactions.
    
    This model allows setting specific permissions for investors on individual documents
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
    
    # Permission overrides (None = inherit from transaction level)
    can_download_override = models.BooleanField(
        null=True, 
        blank=True, 
        default=None,
        help_text="Override download permission for this document. None means inherit from transaction."
    )
    can_edit_override = models.BooleanField(
        null=True, 
        blank=True, 
        default=None,
        help_text="Override version request permission for this document. None means inherit from transaction."
    )
    
    # PERFORMANCE OPTIMIZATION: Add denormalized effective permissions
    # These are computed and stored to avoid runtime calculation for large datasets
    effective_can_download = models.BooleanField(
        default=False,
        help_text="Computed effective download permission (including inheritance)"
    )
    effective_can_edit = models.BooleanField(
        default=False,
        help_text="Computed effective version request permission (including inheritance)"
    )
    effective_inherited_from_type = models.CharField(
        max_length=20, 
        choices=[
            ('transaction', 'Transaction'),
            ('folder', 'Folder'),
            ('custom', 'Custom')
        ],
        default='transaction',
        help_text="Source of the effective permission"
    )
    effective_inherited_from_name = models.CharField(
        max_length=255, 
        blank=True,
        help_text="Name of the document/folder/transaction the permission is inherited from"
    )
    
    # Audit fields
    set_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, 
        on_delete=models.CASCADE,
        help_text="User who set these permissions"
    )
    set_at = models.DateTimeField(auto_now=True)
    
    # Cache invalidation tracking
    computed_at = models.DateTimeField(
        auto_now=True,
        help_text="When the effective permissions were last computed"
    )
    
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
            # For cache invalidation queries
            models.Index(
                fields=['computed_at'], 
                name='core_tidp_computed_idx'
            ),
            # For finding permissions by document across transactions
            models.Index(
                fields=['document', 'investor_access'], 
                name='core_tidp_doc_inv_idx'
            ),
        ]

    def __str__(self):
        return f"Permission: {self.investor_access.investor.company_name} -> {self.document.document_name} in {self.transaction}"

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
        
        # If no overrides are set, we might want to delete this record instead
        # But only if it's not being created to track custom inheritance
        force_save = kwargs.pop('force_save', False)
        
        # IMPORTANT: If force_save=True, always save regardless of override values
        # This is needed for folder permissions that need explicit values for inheritance
        if not force_save and self.can_download_override is None and self.can_edit_override is None:
            # No overrides set - check if we should delete instead
            if self.pk:  # Existing record - delete it
                self.delete()
                return
            else:  # New record with no overrides - only save if explicitly forced
                return
        
        # Compute effective permissions before saving
        self._compute_effective_permissions()
        
        super().save(*args, **kwargs)
    
    def _compute_effective_permissions(self):
        """Compute and store effective permissions based on inheritance chain"""
        # Start with transaction-level defaults
        transaction_access = self.investor_access
        
        # Apply overrides from this record
        self.effective_can_download = (
            self.can_download_override 
            if self.can_download_override is not None 
            else transaction_access.can_download
        )
        
        self.effective_can_edit = (
            self.can_edit_override 
            if self.can_edit_override is not None 
            else transaction_access.can_edit
        )
        
        # Determine inheritance source
        if self.can_download_override is not None or self.can_edit_override is not None:
            self.effective_inherited_from_type = 'custom'
            self.effective_inherited_from_name = self.document.document_name
        else:
            self.effective_inherited_from_type = 'transaction'
            self.effective_inherited_from_name = 'Transaction Default'
    
    @classmethod
    def get_or_create_for_document(cls, transaction, investor_access, document, **permission_overrides):
        """
        Get or create a permission record for a specific document.
        Useful for setting permissions programmatically.
        """
        defaults = {
            'set_by': permission_overrides.pop('set_by', None),
            **permission_overrides
        }
        
        permission, created = cls.objects.get_or_create(
            transaction=transaction,
            investor_access=investor_access,
            document=document,
            defaults=defaults
        )
        
        if not created and permission_overrides:
            # Update existing record
            for field, value in permission_overrides.items():
                setattr(permission, field, value)
            permission.save()
        
        return permission, created
    
    @classmethod
    def bulk_update_effective_permissions(cls, transaction, investor_access, effective_permissions_dict):
        """
        Bulk update effective permissions for multiple documents.
        Used for performance optimization during large operations.
        
        Args:
            transaction: Transaction instance
            investor_access: TransactionAccess instance
            effective_permissions_dict: Dict mapping document_id to permission data
        """
        # Get existing permission records
        existing_permissions = cls.objects.filter(
            transaction=transaction,
            investor_access=investor_access
        ).in_bulk(field_name='document_id')
        
        # Prepare records for bulk operations
        records_to_create = []
        records_to_update = []
        
        for doc_id, perm_data in effective_permissions_dict.items():
            if doc_id in existing_permissions:
                # Update existing record
                perm = existing_permissions[doc_id]
                perm.effective_can_download = perm_data['can_download']
                perm.effective_can_edit = perm_data['can_edit']
                perm.effective_inherited_from_type = perm_data.get('inherited_from_type', 'transaction')
                perm.effective_inherited_from_name = perm_data.get('inherited_from_name', 'Transaction Default')
                records_to_update.append(perm)
            else:
                # Create new record
                records_to_create.append(cls(
                    transaction=transaction,
                    investor_access=investor_access,
                    document_id=doc_id,
                    effective_can_download=perm_data['can_download'],
                    effective_can_edit=perm_data['can_edit'],
                    effective_inherited_from_type=perm_data.get('inherited_from_type', 'transaction'),
                    effective_inherited_from_name=perm_data.get('inherited_from_name', 'Transaction Default'),
                    set_by=perm_data.get('set_by')
                ))
        
        # Perform bulk operations
        if records_to_create:
            cls.objects.bulk_create(records_to_create, ignore_conflicts=True)
        
        if records_to_update:
            cls.objects.bulk_update(
                records_to_update, 
                ['effective_can_download', 'effective_can_edit', 'effective_inherited_from_type', 'effective_inherited_from_name', 'computed_at']
            ) 