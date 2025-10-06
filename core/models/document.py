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
    
    # PERFORMANCE OPTIMIZATION: Add denormalized hierarchy data for fast permission resolution
    hierarchy_path = models.TextField(
        blank=True, 
        help_text="Comma-separated parent document IDs from root to this document (for performance)"
    )
    hierarchy_depth = models.PositiveIntegerField(
        default=0,
        help_text="Depth in the folder hierarchy (0 = root level)"
    )

    class Meta:
        db_table = 'documents'
        indexes = [
            # Existing indexes
            models.Index(fields=['dataroom', 'parent']),
            models.Index(fields=['dataroom', 'archived']),
            # NEW: Performance indexes for permission resolution
            models.Index(fields=['hierarchy_path'], name='documents_hierarchy_path_idx'),
            models.Index(fields=['hierarchy_depth'], name='documents_hierarchy_depth_idx'),
            models.Index(fields=['dataroom', 'hierarchy_depth'], name='documents_dataroom_depth_idx'),
        ]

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

    def get_ancestor_ids(self):
        """
        Get all ancestor document IDs efficiently using the hierarchy_path field.
        Returns list of UUIDs from immediate parent to root.
        """
        ancestor_ids = []
        
        # First add immediate parent (not included in hierarchy_path)
        if self.parent:
            ancestor_ids.append(self.parent.id)
        
        # Then add ancestors from hierarchy_path (grandparents and above)
        if self.hierarchy_path:
            try:
                hierarchy_ancestor_ids = [uuid.UUID(id_str) for id_str in self.hierarchy_path.split(',') if id_str.strip()]
                ancestor_ids.extend(hierarchy_ancestor_ids)
            except (ValueError, AttributeError):
                # Fallback to slow method if hierarchy_path is corrupted
                logger.warning(f"Corrupted hierarchy_path for document {self.id}, using fallback method")
                return self._get_ancestor_ids_fallback()
        
        return ancestor_ids
    
    def _get_ancestor_ids_fallback(self):
        """Fallback method for getting ancestor IDs (slower but reliable)"""
        ancestor_ids = []
        current = self.parent
        while current:
            ancestor_ids.append(current.id)
            current = current.parent
        return ancestor_ids
    
    def get_descendant_ids(self):
        """
        Get all descendant document IDs efficiently.
        Returns all documents that are children or deeper descendants of this folder.
        """
        if not self.is_folder:
            return []
        
        # Get direct children using parent relationship
        direct_children = Document.objects.filter(
            dataroom=self.dataroom,
            parent=self,
            archived=False
        ).values_list('id', flat=True)
        
        # Get deeper descendants using hierarchy_path 
        # (documents that have this folder's ID in their hierarchy path)
        deeper_descendants = Document.objects.filter(
            dataroom=self.dataroom,
            hierarchy_path__contains=str(self.id),
            archived=False
        ).values_list('id', flat=True)
        
        # Combine both sets and remove duplicates
        all_descendant_ids = list(set(list(direct_children) + list(deeper_descendants)))
        
        return all_descendant_ids

    def _update_hierarchy_info(self):
        """Update denormalized hierarchy data for performance optimization"""
        try:
            # Build hierarchy path from parent chain
            path_ids = []
            current = self.parent
            depth = 0
            
            while current:
                path_ids.append(str(current.id))
                current = current.parent
                depth += 1
            
            # Store path from root to immediate parent (reversed)
            self.hierarchy_path = ','.join(reversed(path_ids))
            self.hierarchy_depth = depth
            
        except Exception as e:
            logger.error(f"Error updating hierarchy info for document {self.id}: {str(e)}")
            # Set safe defaults
            self.hierarchy_path = ''
            self.hierarchy_depth = 0

    def save(self, *args, **kwargs):
        # Update document_path based on parent hierarchy
        self.document_path = self.full_path
        
        # Update hierarchy information for performance optimization
        self._update_hierarchy_info()
        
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
        
        # If hierarchy changed, update children's hierarchy info
        if not is_new and self.is_folder:
            self._update_children_hierarchy()

    def _update_children_hierarchy(self):
        """Update hierarchy information for all children when this folder's hierarchy changes"""
        try:
            children = Document.objects.filter(parent=self)
            for child in children:
                child._update_hierarchy_info()
                # Use update() to avoid triggering full save() which could cause recursion
                Document.objects.filter(pk=child.pk).update(
                    hierarchy_path=child.hierarchy_path,
                    hierarchy_depth=child.hierarchy_depth
                )
        except Exception as e:
            logger.error(f"Error updating children hierarchy for document {self.id}: {str(e)}")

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
                
                try:
                    # Delete all transaction links
                    transaction_links.delete()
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
    def active_child_folders_count(self):
        """Returns the count of non-archived child folders for this folder"""
        try:
            return self.children.filter(archived=False, is_folder=True).count()
        except Exception as e:
            logger.error(f"Error getting active child folders count for document {self.id}: {str(e)}")
            return 0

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
