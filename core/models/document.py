import uuid
import logging
from django.db import models
from .base_model import BaseModel
from .custom_user import CustomUser
from .dataroom import Dataroom
from core.utils.document_utils import get_document_icon_class

logger = logging.getLogger(__name__)


class Document(BaseModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    dataroom = models.ForeignKey(
        Dataroom,
        on_delete=models.CASCADE,
        related_name='documents'
    )
    parent = models.ForeignKey(
        'self',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='children'
    )
    owner = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='owned_documents'
    )
    document_name = models.CharField(max_length=255)
    is_folder = models.BooleanField(default=False)
    latest_version = models.ForeignKey(
        'core.DocumentVersion',  # Use string reference to avoid circular import
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='+'
    )
    document_path = models.CharField(max_length=1024)
    document_type = models.CharField(max_length=50)
    size = models.BigIntegerField(null=True, blank=True)
    restricted_access = models.BooleanField(default=False)
    encrypted = models.BooleanField(default=False)
    watermark_enabled = models.BooleanField(default=False)
    archived = models.BooleanField(default=False)  # New field to indicate if document is archived
    hierarchy_depth = models.IntegerField(default=0)  # Depth in the folder hierarchy (0 = root level)
    hierarchy_path = models.TextField(default='')  # Full path for hierarchy navigation

    class Meta:
        db_table = 'documents'

    def __str__(self):
        return self.document_name

    @property
    def current_version(self):
        """Returns the current version number of the document"""
        return self.latest_version.version_number if self.latest_version else 0

    @property
    def version_count(self):
        """Returns the total number of versions for this document"""
        return self.versions.count()

    @property
    def latest_unarchived_version(self):
        """Returns the latest non-archived version of the document"""
        return self.versions.filter(archived=False).order_by('-version_number').first()

    @property
    def full_path(self):
        """Dynamically generate the full path based on parent hierarchy"""
        if not self.parent:
            return f"/{self.document_name}" if self.document_name != '/' else '/'
        
        parent_path = self.parent.full_path.rstrip('/')
        return f"{parent_path}/{self.document_name}"
    
    def _calculate_hierarchy_fields(self):
        """Calculate hierarchy_depth and hierarchy_path fields"""
        # Calculate depth by counting parent levels
        depth = 0
        current = self.parent
        while current:
            depth += 1
            current = current.parent
        
        self.hierarchy_depth = depth
        
        # Build hierarchy path for efficient querying
        path_parts = []
        current = self
        while current:
            path_parts.insert(0, current.document_name)
            current = current.parent
        
        self.hierarchy_path = '/'.join(path_parts)

    def save(self, *args, **kwargs):
        # Update document_path based on parent hierarchy
        self.document_path = self.full_path
        
        # Calculate hierarchy_depth and hierarchy_path
        self._calculate_hierarchy_fields()
        
        # Check if this is an existing document being archived
        is_new = self.pk is None  # Check if this is a new document
        should_remove_from_transactions = False
        
        if not is_new:
            # Get the current state from the database to check if archived has changed
            old_instance = Document.objects.filter(pk=self.pk).first()
            if old_instance and not old_instance.archived and self.archived:
                # Document is being archived now
                should_remove_from_transactions = True
            
        # Save the document
        super().save(*args, **kwargs)
        
        # If this is a new document, grant owner access permissions
        if is_new:
            from .document_access import DocumentAccess
            DocumentAccess.grant_owner_access(self)
            
        # If document was archived, remove from transactions
        if should_remove_from_transactions:
            self.remove_from_transactions()

    def remove_from_transactions(self):
        """Remove this document from all linked transactions when archived"""
        try:
            # Import here to avoid circular imports
            from .transaction.transaction_document import TransactionDocument
            
            # Find all transaction links for this document
            transaction_links = TransactionDocument.objects.filter(document=self)
            
            if transaction_links.exists():
                count = transaction_links.count()
                transaction_ids = list(transaction_links.values_list('transaction_id', flat=True))
                
                logger.info(f"Removing archived document {self.id} from {count} transactions: {transaction_ids}")
                
                try:
                    # Delete all transaction links
                    transaction_links.delete()
                    logger.info(f"Successfully removed document {self.id} from {count} transactions")
                except Exception as e:
                    logger.error(f"Error deleting transaction links for document {self.id}: {str(e)}")
                    raise
                    
        except Exception as e:
            logger.error(f"Error in remove_from_transactions for document {self.id}: {str(e)}")
            raise

    @property
    def icon_class(self):
        """Returns the appropriate Bootstrap icon class based on document type"""
        return get_document_icon_class(
            is_folder=self.is_folder,
            document_type=self.document_type,
            document_name=self.document_name
        )

    @classmethod
    def get_active_document_count(cls, business_profile):
        """Returns count of non-archived documents for a business profile"""
        from .dataroom import Dataroom
        return cls.objects.filter(
            dataroom__business_profile=business_profile,
            archived=False,
            is_folder=False  # Don't count folders
        ).count()

    @property
    def active_children_count(self):
        """Returns the count of non-archived children for this folder"""
        try:
            return self.children.filter(archived=False).count()
        except Exception as e:
            logger.error(f"Error getting active children count for document {self.id}: {str(e)}")
            return 0  # Return 0 as a safe default

    @property
    def total_size(self):
        """Returns the total size of all non-archived files in this folder and subfolders"""
        if not self.is_folder:
            return self.size or 0
        
        def get_folder_size(folder):
            total = 0
            try:
                # Get direct children
                children = Document.objects.filter(parent=folder, archived=False)
                
                # Sum up file sizes
                for child in children:
                    if child.is_folder:
                        total += get_folder_size(child)
                    else:
                        total += child.size or 0
            except Exception as e:
                logger.error(f"Error calculating folder size for document {folder.id}: {str(e)}")
                # Continue with what we have so far
            return total
        
        try:
            return get_folder_size(self)
        except Exception as e:
            logger.error(f"Error calculating total size for document {self.id}: {str(e)}")
            return 0  # Return 0 as a safe default
