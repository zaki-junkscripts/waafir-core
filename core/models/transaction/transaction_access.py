from django.db import models
from django.conf import settings
from django.core.cache import cache
from ..base_model import BaseModel
from .transaction import Transaction
import logging

logger = logging.getLogger(__name__)


class TransactionAccess(BaseModel):
    transaction = models.ForeignKey(Transaction, on_delete=models.CASCADE, related_name='access_permissions')
    investor = models.ForeignKey('core.BusinessProfile', on_delete=models.CASCADE, related_name='transaction_access', null=True, blank=True)
    email = models.EmailField(null=True, blank=True)
    invitation_token = models.CharField(max_length=255, null=True, blank=True)
    invitation_accepted = models.BooleanField(default=False)
    granted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='granted_transaction_access', null=True, blank=True)
    can_view = models.BooleanField(default=True)
    can_download = models.BooleanField(default=False)
    can_edit = models.BooleanField(default=False)

    class Meta:
        verbose_name_plural = "Transaction Access"
        unique_together = ('transaction', 'email')

    def __str__(self):
        if self.investor:
            return f"Access for {self.investor.company_name} on Transaction {self.transaction.id}"
        return f"Pending invitation for {self.email} on Transaction {self.transaction.id}"

    def save(self, *args, **kwargs):
        """Override save to clear caches when transaction-level permissions change"""
        # Check if this is an update and if permissions changed
        if self.pk:
            try:
                old_instance = TransactionAccess.objects.get(pk=self.pk)
                if (old_instance.can_download != self.can_download or 
                    old_instance.can_edit != self.can_edit):
                    # Transaction-level permissions changed, clear all caches
                    logger.info(f"Transaction-level permissions changed for TransactionAccess {self.id}, clearing caches")
                    self.force_clear_all_caches()
            except TransactionAccess.DoesNotExist:
                pass  # New instance
        
        super().save(*args, **kwargs)

    def get_effective_document_permissions(self, document):
        """
        Get effective permissions for a specific document, considering inheritance hierarchy.
        
        Args:
            document: Document instance
            
        Returns:
            dict: Permission data with inheritance information
        """
        # Check cache first
        cache_key = f"perm:{self.transaction.id}:{self.id}:{document.id}"
        cached_result = cache.get(cache_key)
        if cached_result:
            logger.debug(f"[CACHED PERMISSION] Using cached permissions for Document {document.id} ({document.document_name})")
            return cached_result
        
        logger.debug(f"\n[PERMISSION CALCULATION] Document {document.id} ({document.document_name}) for TransactionAccess {self.id}")
        
        # View is always True for all investors, edit uses transaction default
        result = {
            'can_view': True,
            'can_download': self.can_download,  # Start with transaction default
            'can_edit': self.can_edit,          # Always use transaction default
            'is_inherited': True,
            'inherited_from_type': 'transaction',
            'inherited_from_name': 'Transaction Default'
        }
        
        logger.debug(f"  Initial from transaction: can_download={self.can_download}, can_edit={self.can_edit}")
        
        # Check if document is actually in this transaction
        from .transaction_document import TransactionDocument
        if not TransactionDocument.objects.filter(
            transaction=self.transaction,
            document=document
        ).exists():
            logger.error(f"  ERROR: Document {document.id} not found in transaction {self.transaction.id}")
            return result  # Return transaction defaults instead of None
        
        # Get ancestor IDs for hierarchy traversal
        ancestor_ids = document.get_ancestor_ids()
        
        logger.debug(f"  Document parent: {document.parent.id if document.parent else 'None'}")
        logger.debug(f"  Ancestor IDs: {ancestor_ids}")
        
        # Get any download permission overrides for this hierarchy
        from .transaction_investor_document_permission import TransactionInvestorDocumentPermission
        overrides = TransactionInvestorDocumentPermission.objects.filter(
            transaction=self.transaction,
            investor_access=self,
            document_id__in=[document.id] + ancestor_ids
        ).select_related('document')
        
        logger.debug(f"  Found {overrides.count()} download permission overrides")
        if overrides.exists():
            logger.debug("  Permission override details:")
            for override in overrides:
                logger.debug(f"    - Document {override.document.id} ({override.document.document_name}):")
                logger.debug(f"      download_override={override.can_download_override} (None=inherit)")
        else:
            logger.debug("  No overrides found, using transaction defaults")
        
        # Create lookup map for fast access
        override_map = {str(perm.document_id): perm for perm in overrides}
        
        # Check overrides from document up to root (closest takes precedence)
        documents_to_check = [document.id] + ancestor_ids
        for doc_id in documents_to_check:
            doc_key = str(doc_id)
            if doc_key in override_map:
                perm = override_map[doc_key]
                logger.debug(f"  Checking override for document {doc_id} ({perm.document.document_name}):")
                
                # Apply download override if it exists
                if perm.can_download_override is not None:
                    result['can_download'] = bool(perm.can_download_override)
                    logger.debug(f"    Applied download override: {perm.can_download_override}")
                    
                    if doc_id == document.id:
                        result['is_inherited'] = False
                        result['inherited_from_type'] = 'custom'
                        result['inherited_from_name'] = document.document_name
                        logger.debug(f"    Setting is_inherited=False for document-specific download override")
                    else:
                        result['is_inherited'] = True
                        result['inherited_from_type'] = 'folder'
                        result['inherited_from_name'] = perm.document.document_name
                        logger.debug(f"    Setting is_inherited=True for folder download override from {perm.document.document_name}")
                
                # Found override, stop looking (closest ancestor wins)
                break
        
        logger.debug(f"  FINAL permission result:")
        logger.debug(f"    can_download: {result['can_download']}")
        logger.debug(f"    can_edit: {result['can_edit']}")
        logger.debug(f"    is_inherited: {result['is_inherited']}")
        logger.debug(f"    inherited_from_type: {result['inherited_from_type']}")
        logger.debug(f"    inherited_from_name: {result['inherited_from_name']}")
        
        # Ensure boolean values
        result['can_download'] = bool(result['can_download'])
        result['can_edit'] = bool(result['can_edit'])
        
        # Cache result for 15 minutes
        cache.set(cache_key, result, 900)
        return result

    def get_bulk_document_permissions(self, document_ids):
        """
        Get permissions for multiple documents efficiently with minimal database queries.
        
        Args:
            document_ids: List of document IDs
            
        Returns:
            dict: Mapping of document_id to permission data
        """
        if not document_ids:
            return {}
        
        # Check cache for bulk results
        cache_key = f"bulk_perm:{self.transaction.id}:{self.id}:{hash(tuple(sorted(document_ids)))}"
        cached_result = cache.get(cache_key)
        if cached_result:
            return cached_result
        
        # Get all documents with hierarchy info in one query
        from core.models import Document
        documents = Document.objects.filter(
            id__in=document_ids
        ).only('id', 'document_name', 'hierarchy_path', 'hierarchy_depth')
        
        # Build all unique document IDs we need to check (documents + all their ancestors)
        all_relevant_ids = set(document_ids)
        doc_hierarchy_map = {}
        
        for doc in documents:
            ancestor_ids = doc.get_ancestor_ids()
            doc_hierarchy_map[str(doc.id)] = {
                'document': doc,
                'ancestors': ancestor_ids
            }
            all_relevant_ids.update(str(aid) for aid in ancestor_ids)
        
        # Get all relevant permission overrides in one query
        from .transaction_investor_document_permission import TransactionInvestorDocumentPermission
        overrides = TransactionInvestorDocumentPermission.objects.filter(
            transaction=self.transaction,
            investor_access=self,
            document_id__in=all_relevant_ids
        ).select_related('document')
        
        # Create lookup map for O(1) access
        override_map = {str(perm.document_id): perm for perm in overrides}
        
        # Calculate effective permissions for all documents
        results = {}
        for doc_id in document_ids:
            doc_key = str(doc_id)
            if doc_key not in doc_hierarchy_map:
                continue
                
            doc_info = doc_hierarchy_map[doc_key]
            doc = doc_info['document']
            ancestor_ids = doc_info['ancestors']
            
            # Start with transaction defaults
            result = {
                'can_view': True,
                'can_download': self.can_download,
                'can_edit': self.can_edit,
                'is_inherited': True,
                'inherited_from_type': 'transaction',
                'inherited_from_name': 'Transaction Default'
            }
            
            # Check overrides from document up to root
            documents_to_check = [doc.id] + ancestor_ids
            for check_doc_id in documents_to_check:
                check_key = str(check_doc_id)
                if check_key in override_map:
                    perm = override_map[check_key]
                    
                    # Apply download override
                    if perm.can_download_override is not None:
                        result['can_download'] = perm.can_download_override
                        if check_doc_id == doc.id:
                            result['inherited_from_type'] = 'custom'
                            result['inherited_from_name'] = doc.document_name
                            result['is_inherited'] = False
                        else:
                            result['inherited_from_type'] = 'folder'
                            result['inherited_from_name'] = perm.document.document_name
                            result['is_inherited'] = True
                    
                    # Found override, stop looking
                    break
            
            results[doc_key] = result
        
        # Cache results for 15 minutes
        cache.set(cache_key, results, 900)
        return results

    def has_custom_document_permissions(self):
        """
        Check if this investor has any custom document-level permissions in this transaction.
        Used for showing "Custom" labels in the UI.
        
        Returns:
            bool: True if investor has custom permissions
        """
        from .transaction_investor_document_permission import TransactionInvestorDocumentPermission
        
        logger.info(f"Checking custom document permissions for TransactionAccess ID: {self.id}, Transaction ID: {self.transaction.id}, Investor: {self.investor}")
        
        # Only count records that actually have download overrides (not None values)
        result = TransactionInvestorDocumentPermission.objects.filter(
            transaction=self.transaction,
            investor_access=self
        ).filter(
            can_download_override__isnull=False
        ).exists()
        
        logger.info(f"has_custom_document_permissions result: {result} for TransactionAccess ID: {self.id}")
        
        # Log count for additional context
        count = TransactionInvestorDocumentPermission.objects.filter(
            transaction=self.transaction,
            investor_access=self
        ).filter(
            can_download_override__isnull=False
        ).count()
        logger.info(f"Total custom document permissions count: {count} for TransactionAccess ID: {self.id}")
        return result

    def set_document_permission(self, document, permissions, set_by_user):
        """
        Set custom download permissions for a specific document.
        
        Args:
            document: Document instance
            permissions: Dict with 'can_download' key
            set_by_user: User who is setting the permissions
            
        Returns:
            TransactionInvestorDocumentPermission instance or None if deleted
        """
        from .transaction_investor_document_permission import TransactionInvestorDocumentPermission
        
        # Get the effective inherited permissions for this document (excluding any existing custom override)
        effective_permissions = self._get_effective_permissions_without_custom_override(document)
        
        # Check if the new permissions match the effective inherited permissions (meaning we should inherit)
        should_inherit_download = (
            'can_download' in permissions and 
            permissions['can_download'] == effective_permissions['can_download']
        )
        
        logger.info(f"🔍 DEBUG: Setting document permission for document {document.id} ({document.document_name})")
        logger.info(f"🔍 DEBUG: Transaction default can_download: {self.can_download}")
        logger.info(f"🔍 DEBUG: Effective inherited can_download: {effective_permissions['can_download']}")
        logger.info(f"🔍 DEBUG: New permission can_download: {permissions.get('can_download', 'not specified')}")
        logger.info(f"🔍 DEBUG: Should inherit download: {should_inherit_download}")
        
        # Get existing permission record if it exists
        try:
            perm = TransactionInvestorDocumentPermission.objects.get(
                transaction=self.transaction,
                investor_access=self,
                document=document
            )
            existing_record = True
        except TransactionInvestorDocumentPermission.DoesNotExist:
            perm = TransactionInvestorDocumentPermission(
                transaction=self.transaction,
                investor_access=self,
                document=document,
                set_by=set_by_user
            )
            existing_record = False
        
        # Update download permission - set to None if it should inherit
        if 'can_download' in permissions:
            if should_inherit_download:
                perm.can_download_override = None
            else:
                perm.can_download_override = permissions['can_download']
        
        perm.set_by = set_by_user
        
        # Save or delete based on whether any overrides remain
        if perm.can_download_override is None:
            # No overrides needed - delete if exists, otherwise do nothing
            if existing_record:
                perm.delete()
                perm = None
                logger.info(f"Deleted custom permission record for document {document.id} as it matches transaction defaults")
            else:
                logger.info(f"No custom permission record needed for document {document.id} as it matches transaction defaults")
        else:
            # Has overrides - save normally
            perm.save()
            logger.info(f"Saved custom permission record for document {document.id}: download={perm.can_download_override}")
        
        # Invalidate related caches
        self._invalidate_permission_caches(document)
        
        # If we deleted a permission record, force clear all caches to ensure fresh data
        if perm is None:
            logger.info(f"Permission record was deleted, forcing cache clear for document {document.id}")
            self.force_clear_all_caches()
        
        return perm

    def _get_effective_permissions_without_custom_override(self, document):
        """
        Get effective permissions for a document, excluding any existing custom override for this specific document.
        This is used to determine if a new permission setting should inherit or create a custom override.
        
        Args:
            document: Document instance
            
        Returns:
            dict: Permission data without considering custom override for this document
        """
        # Start with transaction defaults
        result = {
            'can_view': True,
            'can_download': self.can_download,
            'can_edit': self.can_edit,
        }
        
        # Get ancestor IDs for hierarchy traversal (exclude the document itself)
        ancestor_ids = document.get_ancestor_ids()
        
        logger.debug(f"🔍 DEBUG: _get_effective_permissions_without_custom_override for document {document.id}")
        logger.debug(f"🔍 DEBUG: Ancestor IDs: {ancestor_ids}")
        
        # Get any download permission overrides for ancestors only (not the document itself)
        from .transaction_investor_document_permission import TransactionInvestorDocumentPermission
        overrides = TransactionInvestorDocumentPermission.objects.filter(
            transaction=self.transaction,
            investor_access=self,
            document_id__in=ancestor_ids
        ).select_related('document')
        
        logger.debug(f"🔍 DEBUG: Found {overrides.count()} ancestor permission overrides")
        
        # Create lookup map for fast access
        override_map = {str(perm.document_id): perm for perm in overrides}
        
        # Check overrides from closest ancestor up to root (closest takes precedence)
        for doc_id in ancestor_ids:
            doc_key = str(doc_id)
            if doc_key in override_map:
                perm = override_map[doc_key]
                
                # Apply download override if it exists
                if perm.can_download_override is not None:
                    result['can_download'] = bool(perm.can_download_override)
                
                # Found override, stop looking (closest ancestor wins)
                break
        
        # Ensure boolean values
        result['can_download'] = bool(result['can_download'])
        result['can_edit'] = bool(result['can_edit'])
        
        logger.debug(f"🔍 DEBUG: Final effective permissions: {result}")
        return result

    def apply_folder_permissions_to_hierarchy(self, folder, permissions, set_by_user):
        """
        Apply folder permissions to all descendants efficiently.
        This implements the cascading behavior where folder permissions apply to all contents.
        
        Important: This method intentionally DOES NOT create database records for descendants.
        Instead, descendants inherit permissions through the get_effective_document_permissions
        mechanism that traverses up the hierarchy when permissions are checked.
        
        Args:
            folder: Folder Document instance
            permissions: Dict with permission overrides
            set_by_user: User setting the permissions
        """
        if not folder.is_folder:
            logger.warning(f"Attempting to apply folder permissions to non-folder document {folder.id}")
            return

        
        
        # Get all descendants of this folder
        descendant_ids = folder.get_descendant_ids()

        # STEP 1: Set folder permission FIRST (this must happen before removing child overrides)
        # Always create an explicit override for the folder, even if it matches transaction defaults
        # This ensures children can inherit from the folder rather than the transaction
        from .transaction_investor_document_permission import TransactionInvestorDocumentPermission
        
        # Get or create folder permission record
        logger.info(f"🔍 DEBUG: Step 1 - Creating/updating folder permission record")
        folder_perm, created = TransactionInvestorDocumentPermission.objects.get_or_create(
            transaction=self.transaction,
            investor_access=self,
            document=folder,
            defaults={'set_by': set_by_user}
        )
        
        # Store original values for debugging
        original_download = folder_perm.can_download_override
        
        # Always set explicit overrides for the folder (this is crucial for inheritance)
        # IMPORTANT: Never set to None for folders - always set explicit values
        # even if they match transaction defaults, so descendants can inherit from folder
        if 'can_download' in permissions:
            folder_perm.can_download_override = permissions['can_download']
            logger.info(f"🔍 DEBUG: Set can_download_override from {original_download} to {permissions['can_download']}")
        else:
            # If not specified, use current transaction default but make it explicit
            folder_perm.can_download_override = self.can_download
            logger.info(f"🔍 DEBUG: Set can_download_override to transaction default: {self.can_download}")
            
        folder_perm.set_by = set_by_user
        logger.info(f"🔍 DEBUG: About to save folder permission record")
        
        try:
            folder_perm.save()  # Save normally since we only have download permissions now
        except Exception as e:
            raise

        # STEP 2: Remove existing overrides for descendants (they'll now inherit from folder)
        # IMPORTANT: This is intentional - we don't create records for descendants
        # They should inherit permissions through get_effective_document_permissions()
        logger.info(f"🔍 DEBUG: Step 2 - Removing descendant permission overrides")
        if descendant_ids:
            try:
                deleted_count = TransactionInvestorDocumentPermission.objects.filter(
                    transaction=self.transaction,
                    investor_access=self,
                    document_id__in=descendant_ids
                ).delete()[0]
                logger.info(f"🔍 DEBUG: Removed {deleted_count} descendant permission overrides")
                logger.info(f"🔍 DEBUG: Descendants will inherit permissions from folder {folder.id} - NO database records created")
            except Exception as e:
                logger.error(f"🔍 DEBUG: ERROR deleting descendant permissions: {str(e)}")
                raise

        # STEP 3: Invalidate caches for all affected documents
        logger.info(f"🔍 DEBUG: Step 3 - Invalidating caches")
        cache_keys = [f"perm:{self.transaction.id}:{self.id}:{folder.id}"]
        for desc_id in descendant_ids:
            cache_keys.append(f"perm:{self.transaction.id}:{self.id}:{desc_id}")
        
        if cache_keys:
            cache.delete_many(cache_keys)
            logger.info(f"🔍 DEBUG: Invalidated {len(cache_keys)} cache keys")
        
        # Invalidate bulk cache patterns
        self._invalidate_bulk_caches()
        
        logger.info(f"🔍 DEBUG: Folder permission cascading completed successfully for folder {folder.id}")

        # STEP 4: Verify the save by re-querying the database
        try:
            verification_perm = TransactionInvestorDocumentPermission.objects.get(
                transaction=self.transaction,
                investor_access=self,
                document=folder
            )
            logger.info(f"🔍 DEBUG: VERIFICATION - Re-queried permission record:")
            logger.info(f"🔍 DEBUG: VERIFICATION - ID: {verification_perm.id}")
            logger.info(f"🔍 DEBUG: VERIFICATION - can_download_override: {verification_perm.can_download_override}")
            logger.info(f"🔍 DEBUG: VERIFICATION - set_by: {verification_perm.set_by}")
            logger.info(f"🔍 DEBUG: VERIFICATION - updated_at: {verification_perm.updated_at}")
        except TransactionInvestorDocumentPermission.DoesNotExist:
            logger.error(f"🔍 DEBUG: VERIFICATION FAILED - Permission record not found after save!")
        except Exception as e:
            logger.error(f"🔍 DEBUG: VERIFICATION ERROR: {str(e)}")

    def _invalidate_permission_caches(self, document):
        """Invalidate caches related to a specific document and potentially affected documents"""
        # Invalidate cache for the specific document
        cache_keys = [
            f"perm:{self.transaction.id}:{self.id}:{document.id}",
        ]
        
        # Also invalidate caches for all documents in the same transaction
        # This is necessary because permission changes can affect the entire hierarchy
        from .transaction_document import TransactionDocument
        all_document_ids = TransactionDocument.objects.filter(
            transaction=self.transaction
        ).values_list('document_id', flat=True)
        
        for doc_id in all_document_ids:
            cache_keys.append(f"perm:{self.transaction.id}:{self.id}:{doc_id}")
        
        # Remove duplicates
        cache_keys = list(set(cache_keys))
        
        if cache_keys:
            cache.delete_many(cache_keys)
            logger.debug(f"Invalidated {len(cache_keys)} permission caches for transaction {self.transaction.id}")
        
        # Also invalidate bulk caches that might contain this document
        self._invalidate_bulk_caches()

    def _invalidate_bulk_caches(self):
        """Invalidate bulk permission caches for this transaction and investor"""
        # Clear specific bulk cache keys that we know about
        cache_keys_to_clear = [
            f"bulk_perm:{self.transaction.id}:{self.id}:",
        ]
        
        # Since Django cache doesn't support pattern deletion, we'll clear some known patterns
        # and rely on cache expiration for others
        # In production, consider using Redis with pattern support
        
        # Clear any cached bulk results by invalidating the transaction-level cache
        from .transaction_document import TransactionDocument
        all_document_ids = TransactionDocument.objects.filter(
            transaction=self.transaction
        ).values_list('document_id', flat=True)
        
        # Create a hash for the bulk cache key
        if all_document_ids:
            import hashlib
            sorted_ids = tuple(sorted(all_document_ids))
            bulk_hash = hashlib.md5(str(sorted_ids).encode()).hexdigest()
            cache_keys_to_clear.append(f"bulk_perm:{self.transaction.id}:{self.id}:{bulk_hash}")
        
        # Delete the cache keys we can identify
        for key in cache_keys_to_clear:
            cache.delete(key)
        
        logger.debug(f"Invalidated bulk permission caches for transaction {self.transaction.id}")

    def cleanup_redundant_custom_permissions(self):
        """
        Clean up custom document permissions that now match transaction defaults.
        This should be called after updating transaction-level permissions.
        """
        from .transaction_investor_document_permission import TransactionInvestorDocumentPermission
        
        logger.info(f"Cleaning up redundant custom permissions for TransactionAccess ID: {self.id}")
        
        # Get all custom permissions for this transaction access that have actual overrides
        custom_permissions = TransactionInvestorDocumentPermission.objects.filter(
            transaction=self.transaction,
            investor_access=self
        ).filter(
            can_download_override__isnull=False
        ).select_related('document')
        logger.info(f"🔍------------------DEBUG: Found {custom_permissions.count()} custom permissions to check")
        permissions_to_delete = []
        
        for perm in custom_permissions:
            # Check if download override is redundant
            if perm.can_download_override != self.can_download:
                logger.info(f"----------Permission record {perm.id} still needed - download override {perm.can_download_override} != transaction default {self.can_download}")
            else:
                # Override matches default, can be removed
                permissions_to_delete.append(perm.id)
                logger.info(f"----------Marking permission record {perm.id} for deletion (download override matches transaction default)")
        
        # Delete redundant permission records
        if permissions_to_delete:
            deleted_count = TransactionInvestorDocumentPermission.objects.filter(
                id__in=permissions_to_delete
            ).delete()[0]
            logger.info(f"Deleted {deleted_count} redundant permission records")
        
        # Invalidate all permission caches for this investor
        self._invalidate_all_caches()
        
        return len(permissions_to_delete)

    def _invalidate_all_caches(self):
        """Invalidate all permission caches for this transaction access"""
        # Get all documents in this transaction to invalidate their caches
        from .transaction_document import TransactionDocument
        
        document_ids = TransactionDocument.objects.filter(
            transaction=self.transaction
        ).values_list('document_id', flat=True)
        
        cache_keys = []
        for doc_id in document_ids:
            cache_keys.append(f"perm:{self.transaction.id}:{self.id}:{doc_id}")
        
        if cache_keys:
            cache.delete_many(cache_keys)
        
        # Also invalidate bulk cache patterns
        self._invalidate_bulk_caches() 

    def force_clear_all_caches(self):
        """
        Force clear all permission caches for this transaction access.
        Use this when you want to ensure fresh permission data.
        """
        logger.info(f"Force clearing all permission caches for TransactionAccess ID: {self.id}")
        self._invalidate_all_caches()
        logger.info(f"All permission caches cleared for TransactionAccess ID: {self.id}") 