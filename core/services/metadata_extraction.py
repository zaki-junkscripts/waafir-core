"""
Metadata Extraction Service

Background service for extracting document metadata (summary, language, 
highlights, suggested folder) when documents are uploaded.
Uses S3 document attachments - no text extraction needed.
"""

import logging
import threading
from typing import Optional

logger = logging.getLogger(__name__)


def trigger_metadata_extraction(document_version) -> None:
    """
    Trigger background metadata extraction for a document version.
    
    This spawns a daemon thread to extract metadata without blocking
    the main request.
    
    Args:
        document_version: The DocumentVersion instance to process
    """
    # Don't process folders or archived documents
    doc = document_version.document
    if doc.is_folder or doc.archived:
        return
    
    # Check if document type is supported (skip images for now)
    doc_type = doc.document_type or ""
    if doc_type.startswith("image/"):
        logger.info(
            "Skipping metadata extraction for image document: %s",
            document_version.id
        )
        return
    
    # Skip if no document path
    if not document_version.document_path:
        logger.warning(
            "No document path for version: %s, skipping metadata extraction",
            document_version.id
        )
        return
    
    logger.info(
        "Triggering background metadata extraction for version: %s",
        document_version.id
    )
    
    # Spawn background thread
    thread = threading.Thread(
        target=_extract_and_store_metadata_safe,
        args=(str(document_version.id),),
        daemon=True,
        name=f"metadata-{document_version.id}"
    )
    thread.start()


def _extract_and_store_metadata_safe(version_id: str) -> None:
    """
    Safe wrapper for metadata extraction that catches all exceptions.
    
    This prevents the background thread from crashing silently.
    """
    try:
        _extract_and_store_metadata(version_id)
    except Exception as e:
        logger.exception(
            "Background metadata extraction failed for version %s: %s",
            version_id, e
        )


def _extract_and_store_metadata(version_id: str) -> None:
    """
    Extract and store metadata for a document version.
    
    1. Create/update DocumentArtifact with status='processing'
    2. Call Direct Model API with S3 document attachment
    3. Parse response and update artifact with metadata
    """
    from django.db import close_old_connections
    from core.models import DocumentVersion, DocumentArtifact
    from core.services.direct_model_service import get_client, DirectModelAPIError
    
    # Close any stale DB connections from main thread
    close_old_connections()
    
    try:
        version = DocumentVersion.objects.select_related('document').get(id=version_id)
    except DocumentVersion.DoesNotExist:
        logger.error("Document version not found: %s", version_id)
        return
    
    # Get S3 URI for document attachment
    s3_uri = version.document_path
    if not s3_uri:
        logger.error("No document path for version: %s", version_id)
        return
    
    # Create or get the metadata artifact
    artifact, created = DocumentArtifact.objects.get_or_create(
        document_version=version,
        artifact_type=DocumentArtifact.ArtifactType.METADATA,
        defaults={
            'status': DocumentArtifact.Status.PROCESSING,
            'language': 'en',
        }
    )
    
    if not created:
        # Already exists - check if we should re-process
        if artifact.status == DocumentArtifact.Status.COMPLETED:
            logger.info("Metadata already extracted for version: %s", version_id)
            return
        
        # Update status to processing
        artifact.status = DocumentArtifact.Status.PROCESSING
        artifact.error_message = None
        artifact.save(update_fields=['status', 'error_message', 'updated_at'])
    
    try:
        # Call Direct Model API with S3 attachment
        client = get_client()
        metadata = client.extract_document_metadata(s3_uri=s3_uri)
        
        # Update artifact
        artifact.text = metadata.get("summary", "")
        artifact.highlights = metadata.get("highlights", [])
        artifact.suggested_folder = metadata.get("suggested_folder", "")
        artifact.rename_suggestion = metadata.get("rename_suggestion")
        artifact.detected_language = metadata.get("language", "en")
        artifact.status = DocumentArtifact.Status.COMPLETED
        artifact.error_message = None
        artifact.save()
        
        logger.info(
            "Metadata extraction completed for version %s: language=%s, folder=%s",
            version_id, artifact.detected_language, artifact.suggested_folder
        )
        
    except DirectModelAPIError as e:
        logger.error("Direct Model API error for %s: %s", version_id, e)
        artifact.status = DocumentArtifact.Status.FAILED
        artifact.error_message = str(e)
        artifact.save()
        
    except Exception as e:
        logger.exception("Unexpected error in metadata extraction for %s", version_id)
        artifact.status = DocumentArtifact.Status.FAILED
        artifact.error_message = f"Unexpected error: {e}"
        artifact.save()


def get_document_metadata(document_version) -> Optional[dict]:
    """
    Get stored metadata for a document version.
    
    Returns:
        dict with keys: summary, language, highlights, suggested_folder
        or None if not available
    """
    from core.models import DocumentArtifact
    
    artifact = DocumentArtifact.objects.filter(
        document_version=document_version,
        artifact_type=DocumentArtifact.ArtifactType.METADATA,
        status=DocumentArtifact.Status.COMPLETED,
    ).first()
    
    if not artifact:
        return None
    
    return {
        'summary': artifact.text or '',
        'language': artifact.detected_language or '',
        'highlights': artifact.highlights or [],
        'suggested_folder': artifact.suggested_folder or '',
    }
