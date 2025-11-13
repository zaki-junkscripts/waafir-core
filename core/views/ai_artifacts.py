import logging
import requests
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_GET, require_POST
from django.conf import settings
from core.models import Document, DocumentVersion, DocumentArtifact


logger = logging.getLogger(__name__)


def _version_for_document(document: Document) -> DocumentVersion | None:
    return document.latest_version


# COMMENTED OUT - Summary feature not yet implemented
# @login_required(login_url='login')
# @require_GET
# def get_summary(request, document_id):
#     try:
#         document = Document.objects.get(id=document_id)
#         version = _version_for_document(document)
#         if not version:
#             return JsonResponse({'error': 'No version found'}, status=404)
#         artifact = DocumentArtifact.objects.filter(
#             document_version=version,
#             artifact_type=DocumentArtifact.ArtifactType.SUMMARY,
#             language='en'
#         ).first()
#         if not artifact:
#             return JsonResponse({'summary': None})
#         return JsonResponse({'summary': artifact.text or ''})
#     except Document.DoesNotExist:
#         return JsonResponse({'error': 'Document not found'}, status=404)
#     except Exception as e:
#         logger.error(f"Error in get_summary: {str(e)}")
#         return JsonResponse({'error': 'Unexpected error'}, status=500)


