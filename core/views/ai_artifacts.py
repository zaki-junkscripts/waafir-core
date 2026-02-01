import json
import logging

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse
from django.views.decorators.http import require_POST

from core.models import Document, DocumentAccess, DocumentArtifact, DocumentVersion
from core.permissions import can_view_dataroom_documents
from core.utils.document_text_extractor import (
    DocumentTextExtractionError,
    extract_text_from_version,
)


logger = logging.getLogger(__name__)


def _version_for_document(document: Document) -> DocumentVersion | None:
    return document.latest_version


def _user_can_access_document(user, document: Document) -> bool:
    if not user.is_authenticated:
        return False
    if document.owner_id == user.id:
        return True

    business_profile = getattr(document.dataroom, "business_profile", None)
    if business_profile and can_view_dataroom_documents(user, business_profile):
        return True

    return DocumentAccess.objects.filter(
        document=document,
        access_granted_user=user,
        can_view=True,
    ).exists()


def _get_translate_client():
    """Create a Translate client configured from Django settings.
    
    Uses boto3's default credential chain (IAM roles, environment variables, etc.)
    Only passes explicit credentials if they're configured in settings.
    """
    region = getattr(settings, "AWS_TRANSLATE_REGION_NAME", settings.AWS_S3_REGION_NAME)
    client_kwargs = {
        'service_name': 'translate',
        'region_name': region,
    }
    
    
    aws_access_key_id = getattr(settings, 'AWS_ACCESS_KEY_ID', None)
    aws_secret_access_key = getattr(settings, 'AWS_SECRET_ACCESS_KEY', None)
    
    if aws_access_key_id and aws_secret_access_key:
        client_kwargs['aws_access_key_id'] = aws_access_key_id
        client_kwargs['aws_secret_access_key'] = aws_secret_access_key
    
    return boto3.client(**client_kwargs)


def _chunk_text(text: str, chunk_size: int = 4500):
    """Yield text chunks that respect Amazon Translate 5000 byte limit."""
    idx = 0
    length = len(text)
    while idx < length:
        yield text[idx : idx + chunk_size]
        idx += chunk_size


def _translate_text(full_text: str, target_language: str, source_language: str = 'auto'):
    """
    Translate text using AWS Translate.
    
    Args:
        full_text: Text to translate
        target_language: Target language code (e.g., 'es', 'fr')
        source_language: Source language code, or 'auto' for auto-detection
    """
    translate_client = _get_translate_client()
    translated_parts = []
    detected_language = None

    for chunk in _chunk_text(full_text):
        response = translate_client.translate_text(
            Text=chunk,
            TargetLanguageCode=target_language,
            SourceLanguageCode=source_language,
        )
        translated_parts.append(response.get("TranslatedText", ""))
        detected_language = detected_language or response.get("SourceLanguageCode")

    return "".join(translated_parts), detected_language


@login_required(login_url="login")
@require_POST
def translate_document(request, document_id):
    try:
        document = (
            Document.objects.select_related("dataroom__business_profile", "latest_version")
            .filter(id=document_id, archived=False, is_folder=False)
            .first()
        )
        if not document:
            return JsonResponse({"error": "Document not found"}, status=404)

        if not _user_can_access_document(request.user, document):
            raise PermissionDenied("You are not allowed to translate this document.")

        version = _version_for_document(document)
        if not version:
            return JsonResponse({"error": "Document does not have a translatable version."}, status=400)

        # Check if document type is an image - don't translate images
        if document.document_type and document.document_type.startswith('image/'):
            return JsonResponse({
                "error": "This file does not contain extractable text data. Translation is only available for text-based documents (PDF, DOCX, TXT). Image files cannot be translated."
            }, status=400)

        try:
            payload = json.loads(request.body or "{}")
        except json.JSONDecodeError:
            payload = {}

        target_language = (payload.get("language") or "en").lower()
        if len(target_language) not in (2, 5):
            return JsonResponse({"error": "Invalid language code supplied."}, status=400)

        artifact = DocumentArtifact.objects.filter(
            document_version=version,
            artifact_type=DocumentArtifact.ArtifactType.TRANSLATION,
            language=target_language,
        ).first()

        if artifact and artifact.text:
            return JsonResponse(
                {
                    "translation": artifact.text,
                    "language": target_language,
                    "source_language": artifact.title or "",
                    "cached": True,
                }
            )

        # Extract text - if extraction fails, return user-friendly error
        try:
            extracted_text = extract_text_from_version(version)
        except DocumentTextExtractionError as exc:
            # Provide user-friendly error message
            error_msg = "This file does not contain extractable text data. Translation is only available for text-based documents (PDF, DOCX, TXT). This file type cannot be translated."
            return JsonResponse({"error": error_msg}, status=400)

        # Check for stored source language from metadata extraction
        source_language = 'auto'
        metadata_artifact = DocumentArtifact.objects.filter(
            document_version=version,
            artifact_type=DocumentArtifact.ArtifactType.METADATA,
            status='completed',
        ).first()
        
        if metadata_artifact and metadata_artifact.detected_language:
            # Map common language names to ISO codes
            lang_name = metadata_artifact.detected_language.lower().strip()
            lang_map = {
                'english': 'en', 'spanish': 'es', 'french': 'fr', 'german': 'de',
                'italian': 'it', 'portuguese': 'pt', 'dutch': 'nl', 'russian': 'ru',
                'chinese': 'zh', 'japanese': 'ja', 'korean': 'ko', 'arabic': 'ar',
                'hindi': 'hi', 'turkish': 'tr', 'polish': 'pl', 'swedish': 'sv',
            }
            if lang_name in lang_map:
                source_language = lang_map[lang_name]
                logger.info("Using stored source language '%s' (%s) for translation", lang_name, source_language)
            elif len(lang_name) == 2:
                # Already an ISO code
                source_language = lang_name

        translated_text, detected_language = _translate_text(extracted_text, target_language, source_language)

        DocumentArtifact.objects.update_or_create(
            document_version=version,
            artifact_type=DocumentArtifact.ArtifactType.TRANSLATION,
            language=target_language,
            defaults={
                "text": translated_text,
                "title": detected_language or "",
            },
        )

        return JsonResponse(
            {
                "translation": translated_text,
                "language": target_language,
                "source_language": detected_language or "",
                "cached": False,
            }
        )
    except PermissionDenied as exc:
        return JsonResponse({"error": str(exc)}, status=403)
    except (ClientError, BotoCoreError) as exc:
        logger.error("AWS Translate error for document %s: %s", document_id, exc)
        return JsonResponse(
            {"error": "Translation service is unavailable right now. Please try again later."},
            status=502,
        )
    except Exception as exc:
        logger.exception("Unexpected document translation error for %s", document_id)
        return JsonResponse({"error": "Unexpected error while translating document."}, status=500)

