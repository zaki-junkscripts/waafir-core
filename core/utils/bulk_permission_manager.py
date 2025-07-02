"""
Bulk Permission Manager for handling large-scale permission operations efficiently.
This utility class optimizes database queries and caching for permission management.
"""

import logging
from django.core.cache import cache
from django.db import transaction
from core.models import (
    Document, 
    TransactionAccess, 
    TransactionDocument,
    TransactionInvestorDocumentPermission
)

logger = logging.getLogger(__name__)


class BulkPermissionManager:
    """
    Handles bulk permission operations efficiently for transactions with hundreds of documents.
    
    Key optimizations:
    - Minimal database queries through bulk operations
    - Strategic caching with smart invalidation
    - Batch processing to avoid memory issues
    - Efficient hierarchy traversal using denormalized data
    """
    
    def __init__(self, transaction, investor_access):
        self.transaction = transaction
        self.investor_access = investor_access
        self.cache_key_prefix = f"perm:{transaction.id}:{investor_access.id}"
        self.batch_size = 100  # Process in batches to avoid memory issues
    
    def get_folder_permissions(self, folder_id=None):
        """
        Get permissions for all files in a folder and its subfolders efficiently.
        
        Args:
            folder_id: UUID of folder (None for root level)
            
        Returns:
            dict: Mapping of document_id to permission data
        """
        # Check cache first
        cache_key = f"{self.cache_key_prefix}:folder:{folder_id or 'root'}"
        cached_result = cache.get(cache_key)
        if cached_result:
            logger.debug(f"Cache hit for folder permissions: {folder_id}")
            return cached_result
        
        # Get all documents in folder and subfolders
        if folder_id:
            try:
                folder = Document.objects.get(id=folder_id)
                # Get all documents that have this folder in their hierarchy path
                documents = Document.objects.filter(
                    dataroom=self.transaction.startup.dataroom,
                    hierarchy_path__contains=str(folder_id)
                ).only('id', 'document_name', 'is_folder', 'hierarchy_path', 'hierarchy_depth')
            except Document.DoesNotExist:
                logger.warning(f"Folder {folder_id} not found")
                return {}
        else:
            # Root level - get all transaction documents
            transaction_docs = TransactionDocument.objects.filter(
                transaction=self.transaction
            ).select_related('document').only(
                'document__id', 'document__document_name', 
                'document__is_folder', 'document__hierarchy_path',
                'document__hierarchy_depth'
            )
            documents = [td.document for td in transaction_docs]
        
        # Get bulk permissions for all documents
        document_ids = [doc.id for doc in documents]
        permissions = self.investor_access.get_bulk_document_permissions(document_ids)
        
        # Format results with document metadata
        results = {}
        for doc in documents:
            doc_id = str(doc.id)
            doc_perms = permissions.get(doc_id, {})
            results[doc_id] = {
                'id': str(doc.id),
                'name': doc.document_name,
                'is_folder': doc.is_folder,
                'hierarchy_depth': getattr(doc, 'hierarchy_depth', 0),
                'permissions': doc_perms
            }
        
        # Cache results for 15 minutes
        cache.set(cache_key, results, 900)
        logger.debug(f"Cached folder permissions for {len(results)} documents")
        return results
    
    def set_bulk_permissions(self, document_ids, permissions, set_by_user):
        """
        Set permissions for multiple documents efficiently.
        
        Args:
            document_ids: List of document UUIDs
            permissions: Dict with 'can_download' and/or 'can_edit' keys
            set_by_user: User setting the permissions
            
        Returns:
            dict: Results with success/failure counts
        """
        if not document_ids or not permissions:
            return {'success': False, 'error': 'No documents or permissions provided'}
        
        logger.info(f"Setting bulk permissions for {len(document_ids)} documents")
        
        try:
            with transaction.atomic():
                # Process in batches to avoid memory issues
                total_processed = 0
                total_errors = 0
                
                for i in range(0, len(document_ids), self.batch_size):
                    batch = document_ids[i:i + self.batch_size]
                    
                    try:
                        processed, errors = self._process_permission_batch(
                            batch, permissions, set_by_user
                        )
                        total_processed += processed
                        total_errors += errors
                        
                    except Exception as e:
                        logger.error(f"Error processing batch {i//self.batch_size + 1}: {str(e)}")
                        total_errors += len(batch)
                
                # Invalidate related caches
                self._invalidate_bulk_caches()
                
                return {
                    'success': True,
                    'processed': total_processed,
                    'errors': total_errors,
                    'total': len(document_ids)
                }
                
        except Exception as e:
            logger.error(f"Bulk permission update failed: {str(e)}")
            return {'success': False, 'error': str(e)}
    
    def _process_permission_batch(self, document_ids, permissions, set_by_user):
        """Process a batch of documents for permission updates"""
        processed = 0
        errors = 0
        
        # Get documents for validation
        documents = Document.objects.filter(
            id__in=document_ids
        ).only('id', 'is_folder')
        
        # Validate all documents exist and are in transaction
        valid_doc_ids = []
        for doc in documents:
            if TransactionDocument.objects.filter(
                transaction=self.transaction,
                document=doc
            ).exists():
                valid_doc_ids.append(doc.id)
            else:
                errors += 1
                logger.warning(f"Document {doc.id} not in transaction {self.transaction.id}")
        
        if not valid_doc_ids:
            return processed, errors
        
        # Prepare permission records for bulk operations
        existing_permissions = TransactionInvestorDocumentPermission.objects.filter(
            transaction=self.transaction,
            investor_access=self.investor_access,
            document_id__in=valid_doc_ids
        ).in_bulk(field_name='document_id')
        
        records_to_create = []
        records_to_update = []
        
        for doc_id in valid_doc_ids:
            try:
                if doc_id in existing_permissions:
                    # Update existing record
                    perm = existing_permissions[doc_id]
                    if 'can_download' in permissions:
                        perm.can_download_override = permissions['can_download']
                    if 'can_edit' in permissions:
                        perm.can_edit_override = permissions['can_edit']
                    perm.set_by = set_by_user
                    records_to_update.append(perm)
                else:
                    # Create new record
                    records_to_create.append(TransactionInvestorDocumentPermission(
                        transaction=self.transaction,
                        investor_access=self.investor_access,
                        document_id=doc_id,
                        can_download_override=permissions.get('can_download'),
                        can_edit_override=permissions.get('can_edit'),
                        set_by=set_by_user
                    ))
                
                processed += 1
                
            except Exception as e:
                logger.error(f"Error preparing permission for document {doc_id}: {str(e)}")
                errors += 1
        
        # Perform bulk database operations
        try:
            if records_to_create:
                TransactionInvestorDocumentPermission.objects.bulk_create(
                    records_to_create, 
                    ignore_conflicts=True
                )
                logger.debug(f"Bulk created {len(records_to_create)} permission records")
            
            if records_to_update:
                TransactionInvestorDocumentPermission.objects.bulk_update(
                    records_to_update,
                    ['can_download_override', 'can_edit_override', 'set_by', 'set_at']
                )
                logger.debug(f"Bulk updated {len(records_to_update)} permission records")
                
        except Exception as e:
            logger.error(f"Bulk database operation failed: {str(e)}")
            errors += len(records_to_create) + len(records_to_update)
            processed -= len(records_to_create) + len(records_to_update)
        
        return processed, errors
    
    def cascade_folder_permissions(self, folder_id, permissions, set_by_user):
        """
        Apply folder permissions to entire hierarchy efficiently.
        
        IMPORTANT: This method implements a hierarchical inheritance model where:
        1. An explicit permission record is created/updated for the folder
        2. Any existing custom permission records for descendants are REMOVED
        3. Descendants then inherit permissions from the folder through get_effective_document_permissions
        4. No database records are created for descendants - this is intentional!
        
        Args:
            folder_id: UUID of folder
            permissions: Dict with permission settings
            set_by_user: User setting permissions
            
        Returns:
            dict: Results with affected document count
        """
        try:
            folder = Document.objects.get(id=folder_id)
            if not folder.is_folder:
                return {'success': False, 'error': 'Document is not a folder'}
            
            # Get all descendants
            descendant_ids = folder.get_descendant_ids()
            
            logger.info(f"Cascading permissions for folder {folder_id} with {len(descendant_ids)} descendants")
            logger.info(f"Permissions to apply: {permissions}")
            
            with transaction.atomic():
                # STEP 1: Create/update folder permission record
                folder_perm, created = TransactionInvestorDocumentPermission.objects.get_or_create(
                    transaction=self.transaction,
                    investor_access=self.investor_access,
                    document=folder,
                    defaults={'set_by': set_by_user}
                )
                
                # Set explicit values for the folder (never None - this enables inheritance)
                if 'can_download' in permissions:
                    folder_perm.can_download_override = permissions['can_download']
                else:
                    # Use transaction default
                    folder_perm.can_download_override = self.investor_access.can_download
                    
                if 'can_edit' in permissions:
                    folder_perm.can_edit_override = permissions['can_edit']
                else:
                    # Use transaction default
                    folder_perm.can_edit_override = self.investor_access.can_edit
                
                folder_perm.set_by = set_by_user
                folder_perm.save(force_save=True)  # Always save even if values match defaults
                
                # STEP 2: Remove any existing descendant permission overrides
                # IMPORTANT: We intentionally do not create records for descendants
                # They will inherit from the folder through get_effective_document_permissions
                if descendant_ids:
                    deleted_count = TransactionInvestorDocumentPermission.objects.filter(
                        transaction=self.transaction,
                        investor_access=self.investor_access,
                        document_id__in=descendant_ids
                    ).delete()[0]
                    
                    logger.info(f"Removed {deleted_count} descendant permission overrides")
                    logger.info(f"Descendants will inherit from folder - NO database records created")
                
                # STEP 3: Invalidate caches
                self._invalidate_bulk_caches()
                
                # Return success with counts
                return {
                    'success': True,
                    'folder': str(folder_id),
                    'descendant_count': len(descendant_ids),
                    'overrides_removed': deleted_count if descendant_ids else 0,
                    'message': f"Permissions set for folder and {len(descendant_ids)} descendants"
                }
                
        except Document.DoesNotExist:
            return {'success': False, 'error': f"Folder {folder_id} not found"}
        except Exception as e:
            logger.error(f"Error cascading folder permissions: {str(e)}")
            return {'success': False, 'error': str(e)}
    
    def get_permission_summary(self):
        """
        Get a summary of permission status for this investor in the transaction.
        
        Returns:
            dict: Summary data including custom permission counts
        """
        cache_key = f"{self.cache_key_prefix}:summary"
        cached_result = cache.get(cache_key)
        if cached_result:
            return cached_result
        
        # Count documents in transaction
        total_docs = TransactionDocument.objects.filter(
            transaction=self.transaction
        ).count()
        
        # Count custom permissions
        custom_permissions = TransactionInvestorDocumentPermission.objects.filter(
            transaction=self.transaction,
            investor_access=self.investor_access
        ).count()
        
        # Transaction-level permissions
        transaction_perms = {
            'can_view': True,  # Always true
            'can_download': self.investor_access.can_download,
            'can_edit': self.investor_access.can_edit
        }
        
        result = {
            'total_documents': total_docs,
            'custom_permissions': custom_permissions,
            'has_custom_permissions': custom_permissions > 0,
            'transaction_permissions': transaction_perms,
            'investor_company': self.investor_access.investor.company_name,
            'investor_email': self.investor_access.investor.owner.email
        }
        
        # Cache for 10 minutes
        cache.set(cache_key, result, 600)
        return result
    
    def _invalidate_bulk_caches(self):
        """
        Invalidate caches that might be affected by bulk permission changes.
        """
        # Clear specific cache patterns
        cache_patterns = [
            f"{self.cache_key_prefix}:folder:",
            f"{self.cache_key_prefix}:summary",
            f"bulk_perm:{self.transaction.id}:{self.investor_access.id}:"
        ]
        
        # Note: Django's default cache doesn't support pattern deletion
        # In production, consider using Redis with pattern support
        # For now, we'll clear specific known keys and rely on expiration
        
        cache_keys_to_clear = [
            f"{self.cache_key_prefix}:summary",
            f"{self.cache_key_prefix}:folder:root"
        ]
        
        cache.delete_many(cache_keys_to_clear)
        logger.debug("Invalidated bulk permission caches")
    
    def precompute_permissions(self, force_refresh=False):
        """
        Precompute and cache permissions for all documents in the transaction.
        Useful for warming caches before heavy usage.
        
        Args:
            force_refresh: Whether to force refresh even if cache exists
        """
        cache_key = f"{self.cache_key_prefix}:precomputed"
        
        if not force_refresh and cache.get(cache_key):
            logger.debug("Permissions already precomputed")
            return
        
        logger.info(f"Precomputing permissions for transaction {self.transaction.id}")
        
        # Get all transaction documents
        transaction_docs = TransactionDocument.objects.filter(
            transaction=self.transaction
        ).values_list('document_id', flat=True)
        
        document_ids = list(transaction_docs)
        
        # Process in batches
        for i in range(0, len(document_ids), self.batch_size):
            batch = document_ids[i:i + self.batch_size]
            # This will compute and cache permissions for the batch
            self.investor_access.get_bulk_document_permissions(batch)
        
        # Mark as precomputed
        cache.set(cache_key, True, 3600)  # 1 hour
        logger.info(f"Precomputed permissions for {len(document_ids)} documents") 