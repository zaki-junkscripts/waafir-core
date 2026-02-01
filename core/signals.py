import logging
from threading import local
from django.db.models.signals import post_save, post_delete, pre_save
from django.dispatch import receiver
from django.conf import settings
from django.core.cache import cache

from core.models.document import Document
from core.models.document_version import DocumentVersion
from core.models.transaction.transaction import Transaction
from core.models.transaction.transaction_document import TransactionDocument
from core.utils.sqs_utils import send_portal_event
from core.utils.s3_utils import parse_s3_url
# from core.models.document_artifact import DocumentArtifact  # COMMENTED OUT - Summary feature not yet implemented
# import requests  # COMMENTED OUT - Summary feature not yet implemented


logger = logging.getLogger(__name__)
thread_state = local()


def _get_document_context(document: Document):
    """Helper to extract tenant and dataroom for a document."""
    dataroom = document.dataroom
    business_profile = dataroom.business_profile
    return business_profile, dataroom


@receiver(pre_save, sender=DocumentVersion)
def on_document_version_pre_save(sender, instance: DocumentVersion, **kwargs):
    """
    Cache previous state so post_save can detect whether only the archived flag changed.
    """
    try:
        if not instance.pk:
            return
        previous = (
            DocumentVersion.objects.filter(pk=instance.pk)
            .values("archived", "document_path", "version_number")
            .first()
        )
        if not previous:
            return
        if not hasattr(thread_state, "document_version_prev"):
            thread_state.document_version_prev = {}
        thread_state.document_version_prev[instance.pk] = previous
    except Exception as e:
        logger.error(f"on_document_version_pre_save error: {str(e)}")


@receiver(post_save, sender=DocumentVersion)
def on_document_version_post_save(sender, instance: DocumentVersion, created: bool, **kwargs):
    """Copy new/updated versions to RAG bucket and publish version updated events."""
    try:
        previous_state = None
        if hasattr(thread_state, "document_version_prev"):
            previous_state = thread_state.document_version_prev.pop(instance.pk, None)
        if not created and previous_state:
            only_archived_changed = (
                previous_state["document_path"] == instance.document_path
                and int(previous_state["version_number"]) == int(instance.version_number)
                and previous_state["archived"] != instance.archived
            )
            if only_archived_changed:
                return

        document = instance.document
        business_profile, dataroom = _get_document_context(document)
        # Always emit an event for each new version, including v1
        prev_version = document.versions.filter(version_number=instance.version_number - 1).first()
        _, new_key = parse_s3_url(instance.document_path)
        old_key = None
        if prev_version:
            _, old_key = parse_s3_url(prev_version.document_path)

        event = {
            "eventType": "document.version.updated",
            "tenantId": str(business_profile.id),
            "documentId": str(document.id),
            "newVersion": {
                "s3Key": new_key or "",
                "versionNumber": int(instance.version_number),
            },
        }
        if old_key is not None:
            event["oldVersion"] = {
                "s3Key": old_key,
                "versionNumber": int(instance.version_number - 1),
            }
        send_portal_event(event)
        
        # Trigger background metadata extraction for new document versions
        if created and not instance.archived:
            try:
                from core.services.metadata_extraction import trigger_metadata_extraction
                trigger_metadata_extraction(instance)
            except Exception as meta_error:
                logger.warning(f"Failed to trigger metadata extraction: {str(meta_error)}")
        
    except Exception as e:
        logger.error(f"on_document_version_post_save error: {str(e)}")


@receiver(pre_save, sender=Document)
def on_document_pre_save(sender, instance: Document, **kwargs):
    """Detect archive (delete) transitions to emit document.deleted event."""
    try:
        if not instance.pk:
            return  # new document, nothing to compare
        try:
            old = Document.objects.get(pk=instance.pk)
        except Document.DoesNotExist:
            return

        # If transitioning from not archived to archived, emit deletion event
        if not old.archived and instance.archived:
            business_profile, _ = _get_document_context(instance)
            latest = instance.latest_version
            if latest:
                _, latest_key = parse_s3_url(latest.document_path)
                event = {
                    "eventType": "document.deleted",
                    "s3Key": latest_key or "",
                }
                send_portal_event(event)
        # If transitioning from archived to not archived, emit unarchived event
        if old.archived and not instance.archived:
            business_profile, _ = _get_document_context(instance)
            latest = instance.latest_version
            _, latest_key = parse_s3_url(latest.document_path) if latest else (None, None)
            event = {
                "eventType": "document.unarchived",
                "tenantId": str(business_profile.id),
                "documentId": str(instance.id),
                "s3Key": latest_key or "",
            }
            send_portal_event(event)

        # Detect rename
        if old.document_name != instance.document_name:
            business_profile, _ = _get_document_context(instance)
            latest = instance.latest_version
            _, latest_key = parse_s3_url(latest.document_path) if latest else (None, None)
            event = {
                "eventType": "document.renamed",
                "tenantId": str(business_profile.id),
                "documentId": str(instance.id),
                "oldName": old.document_name,
                "newName": instance.document_name,
                "s3Key": latest_key or "",
            }
            send_portal_event(event)

        # Detect move (path change)
        if old.document_path != instance.document_path:
            business_profile, dataroom = _get_document_context(instance)
            latest = instance.latest_version
            _, latest_key = parse_s3_url(latest.document_path) if latest else (None, None)
            event = {
                "eventType": "document.moved",
                "tenantId": str(business_profile.id),
                "dataroomId": str(dataroom.id),
                "documentId": str(instance.id),
                "oldPath": old.document_path,
                "newPath": instance.document_path,
                "s3Key": latest_key or "",
            }
            send_portal_event(event)
    except Exception as e:
        logger.error(f"on_document_pre_save error: {str(e)}")


@receiver(post_save, sender=Document)
def on_document_post_save(sender, instance: Document, created: bool, **kwargs):
    """
    Invalidate AI Organize cache when a document is created, updated, or archived.
    """
    try:
        # Invalidate AI Organize cache for this dataroom
        # Pattern: ai-organize:data:{dataroom_id}:{stage}:{funding_type}
        dataroom_id = instance.dataroom_id
        pattern = f"ai-organize:data:{dataroom_id}:*"
        if hasattr(cache, "delete_pattern"):
            count = cache.delete_pattern(pattern)
            if count:
                logger.debug("Invalidated %d AI Organize cache keys for dataroom %s", count, dataroom_id)
        else:
            # Fallback for non-redis caches: can't easily delete by pattern
            # Might need to rely on TTL or clear specific keys if known
            pass
            
    except Exception as e:
        logger.error(f"on_document_post_save error: {str(e)}")


@receiver(post_save, sender=Transaction)
def on_transaction_post_save(sender, instance: Transaction, created: bool, **kwargs):
    try:
        dataroom_id = getattr(getattr(instance.startup, 'dataroom', None), 'id', None)
        event_type = "transaction.created" if created else "transaction.updated"
        event = {
            "eventType": event_type,
            "transactionId": str(instance.id),
            "dataroomId": str(dataroom_id) if dataroom_id else "",
            "tenantId": str(instance.startup.id),
            "name": getattr(instance.startup, 'company_name', f"Transaction {instance.id}"),
        }
        send_portal_event(event)
    except Exception as e:
        logger.error(f"on_transaction_post_save error: {str(e)}")


@receiver(post_delete, sender=Transaction)
def on_transaction_post_delete(sender, instance: Transaction, **kwargs):
    try:
        dataroom_id = getattr(getattr(instance.startup, 'dataroom', None), 'id', None)
        event = {
            "eventType": "transaction.deleted",
            "transactionId": str(instance.id),
            "dataroomId": str(dataroom_id) if dataroom_id else "",
            "tenantId": str(instance.startup.id),
            "name": getattr(instance.startup, 'company_name', f"Transaction {instance.id}"),
        }
        send_portal_event(event)
    except Exception as e:
        logger.error(f"on_transaction_post_delete error: {str(e)}")


@receiver(post_save, sender=TransactionDocument)
def on_transaction_document_post_save(sender, instance: TransactionDocument, created: bool, **kwargs):
    try:
        document = instance.document
        business_profile, _ = _get_document_context(document)
        # Use the specific version key stored for the document
        doc_version = document.versions.filter(version_number=instance.version).first()
        _, s3_key = parse_s3_url(doc_version.document_path) if doc_version else (None, None)
        event = {
            "eventType": "transaction.document.added",
            "transactionId": str(instance.transaction.id),
            "documentId": str(document.id),
            "s3Key": s3_key or "",
            "versionNumber": int(instance.version),
        }
        send_portal_event(event)
    except Exception as e:
        logger.error(f"on_transaction_document_post_save error: {str(e)}")


@receiver(post_delete, sender=TransactionDocument)
def on_transaction_document_post_delete(sender, instance: TransactionDocument, **kwargs):
    try:
        document = instance.document
        # Use the specific version key stored for the document
        doc_version = document.versions.filter(version_number=instance.version).first()
        _, s3_key = parse_s3_url(doc_version.document_path) if doc_version else (None, None)
        event = {
            "eventType": "transaction.document.removed",
            "transactionId": str(instance.transaction.id),
            "documentId": str(document.id),
            "s3Key": s3_key or "",
            "versionNumber": int(instance.version),
        }
        send_portal_event(event)
    except Exception as e:
        logger.error(f"on_transaction_document_post_delete error: {str(e)}")


