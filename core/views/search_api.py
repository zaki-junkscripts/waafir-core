import logging
import requests
from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from django.contrib.auth.decorators import login_required
from core.utils.profile_utils import get_business_profile_for_user
from core.utils.document_text_extractor import (
    DocumentTextExtractionError,
    extract_text_from_version,
)


logger = logging.getLogger(__name__)


# AWS Bedrock Retrieve operation has a 20000 character limit for retrievalQuery.text
# We truncate to 19900 to leave a small buffer
MAX_RAG_QUERY_LENGTH = 19900


def _truncate_rag_query(query: str) -> str:
    """
    Truncate query text to ensure it doesn't exceed AWS Bedrock's 20000 character limit.
    
    Args:
        query: The query text to potentially truncate
        
    Returns:
        Truncated query text (or original if within limit)
    """
    if not query:
        return query
    
    if len(query) <= MAX_RAG_QUERY_LENGTH:
        return query
    
    # Truncate and add indicator
    truncated = query[:MAX_RAG_QUERY_LENGTH]
    logger.warning(
        "RAG query truncated from %d to %d characters to meet AWS Bedrock limit",
        len(query),
        len(truncated)
    )
    return truncated


def _enrich_citations(citations, dataroom=None):
    """
    Enrich citations with document names from the database.
    Matches citations by document ID in URI or by S3 path.
    """
    if not citations:
        return citations
    
    from core.models import DocumentVersion, Document
    import os
    import re
    
    enriched = []
    for citation in citations:
        try:
            uri = citation.get('uri', '') or citation.get('source', '')
            source_name = None
            
            if uri:
                # Try to extract document ID from URI if it's in S3 path format
                uuid_pattern = r'([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})'
                uuid_match = re.search(uuid_pattern, uri, re.IGNORECASE)
                
                if uuid_match:
                    doc_id = uuid_match.group(1)
                    try:
                        # Try to find document by ID
                        if dataroom:
                            doc = Document.objects.filter(
                                id=doc_id,
                                dataroom=dataroom,
                                is_folder=False
                            ).first()
                        else:
                            doc = Document.objects.filter(
                                id=doc_id,
                                is_folder=False
                            ).first()
                        
                        if doc:
                            source_name = doc.document_name
                    except Exception:
                        pass
                
                # If we didn't find by ID, try matching by document_path
                if not source_name:
                    # Extract the S3 key/path from URI
                    s3_key = None
                    if uri.startswith('s3://'):
                        parts = uri.replace('s3://', '').split('/', 1)
                        if len(parts) == 2:
                            s3_key = parts[1]
                    elif 's3.amazonaws.com' in uri or '.s3.' in uri:
                        match = re.search(r'/[^/]+/(.+)', uri)
                        if match:
                            s3_key = match.group(1)
                    
                    if s3_key:
                        if dataroom:
                            doc_version = DocumentVersion.objects.filter(
                                document_path__icontains=s3_key
                            ).select_related('document').filter(
                                document__dataroom=dataroom,
                                document__is_folder=False
                            ).first()
                        else:
                            doc_version = DocumentVersion.objects.filter(
                                document_path__icontains=s3_key
                            ).select_related('document').filter(
                                document__is_folder=False
                            ).first()
                        
                        if doc_version and doc_version.document:
                            source_name = doc_version.document.document_name
                
                # Fallback: try by filename
                if not source_name:
                    filename = os.path.basename(uri)
                    if dataroom:
                        doc_version = DocumentVersion.objects.filter(
                            document_path__endswith=filename
                        ).select_related('document').filter(
                            document__dataroom=dataroom,
                            document__is_folder=False
                        ).first()
                    else:
                        doc_version = DocumentVersion.objects.filter(
                            document_path__endswith=filename
                        ).select_related('document').filter(
                            document__is_folder=False
                        ).first()
                    
                    if doc_version and doc_version.document:
                        source_name = doc_version.document.document_name
            
            # Create enriched citation
            enriched_citation = dict(citation)
            if source_name:
                enriched_citation['source_name'] = source_name
            enriched.append(enriched_citation)
        except Exception as e:
            logger.error(f"Error enriching citation: {e}")
            enriched.append(citation)  # Add original if enrichment fails
    
    return enriched


def _get_active_prompt_config(feature: str):
    """
    Get the active (committed) prompt configuration from the database.
    Returns None if no committed prompt exists.
    """
    try:
        from core.models import AIPromptConfig
        return AIPromptConfig.get_active_prompt(feature)
    except Exception as exc:
        logger.warning("Failed to load prompt config for %s: %s", feature, exc)
        return None


@login_required(login_url='login')
@require_http_methods(["GET", "POST"])
def search(request):
    """
    Proxy endpoint to call the external RAG search API.
    For summary requests (type=summary with document_id), uses POST with prompts from AIPromptConfig.
    For other requests, uses GET with query parameters.
    """
    # Check if this is a summary request that should use POST with prompts
    request_type = request.GET.get('type') or (request.POST.get('type') if request.method == 'POST' else None)
    document_id = request.GET.get('document_id') or (request.POST.get('document_id') if request.method == 'POST' else None)
    
    if request_type == 'summary' and document_id:
        # Handle summary requests with POST using prompts from AIPromptConfig
        return _handle_summary_request(request, document_id)
    
    # Handle regular search requests with GET
    query = request.GET.get('q', '').strip()
    if not query:
        return JsonResponse({'error': 'Missing required parameter: q'}, status=400)
    
    # Truncate query to avoid AWS Bedrock 20000 character limit
    query = _truncate_rag_query(query)

    # Derive tenant and dataroom strictly from the authenticated user's active business profile
    user_bp = get_business_profile_for_user(request)
    if not user_bp or not getattr(user_bp, 'business_profile', None):
        return JsonResponse({'error': 'No active organization selected'}, status=403)

    tenant_id = str(user_bp.business_profile.id)
    params = {
        'q': query,
        'tenant_id': tenant_id,
    }

    transaction_id = (
        request.GET.get('transaction_id')
        or request.session.get('active_transaction_id')
    )
    if transaction_id:
        params['transaction_id'] = transaction_id
    # Add dataroom only if it exists
    try:
        if getattr(user_bp.business_profile, 'dataroom', None):
            dataroom_uuid = str(user_bp.business_profile.dataroom.id)
            if dataroom_uuid:
                params['dataroom_id'] = (
                    dataroom_uuid
                    if dataroom_uuid.startswith('dataroom-')
                    else f'dataroom-{dataroom_uuid}'
                )
    except Exception:
        pass

    logger.info(
        "Proxying search to %s with params: %s",
        settings.RAG_SEARCH_API_URL,
        params,
    )

    api_url = getattr(settings, 'RAG_SEARCH_API_URL', "https://vhzdwmnm4g.execute-api.us-east-1.amazonaws.com/search")
    
    # Add document_id if present
    if document_id:
        params['document_id'] = document_id
        
    if request_type:
        params['type'] = request_type
        
    logger.info(f"Search params: {params}")  # Debug logging

    resp = None
    try:
        resp = requests.get(api_url, params=params, timeout=30)
        resp.raise_for_status()
        
        data = resp.json()
        
        # Enrich citations with document names
        if 'citations' in data and isinstance(data['citations'], list):
            try:
                user_bp = get_business_profile_for_user(request)
                if user_bp and hasattr(user_bp, 'business_profile') and hasattr(user_bp.business_profile, 'dataroom'):
                    dataroom = user_bp.business_profile.dataroom
                else:
                    dataroom = None
            except Exception:
                dataroom = None
            
            data['citations'] = _enrich_citations(data['citations'], dataroom)
                    
        return JsonResponse(data, safe=False)
    except requests.Timeout as e:
        logger.error(f"Search API timeout: {e}")
        return JsonResponse({'error': 'Search service timeout'}, status=504)
    except requests.ConnectionError as e:
        logger.error(f"Search API connection error: {e}")
        return JsonResponse({'error': 'Search service unavailable'}, status=503)
    except requests.HTTPError as e:
        logger.error(f"Search API HTTP error: {e} -> {getattr(e.response, 'text', '')}")
        status = e.response.status_code if e.response is not None else 502
        return JsonResponse({'error': 'Upstream search service error'}, status=status)
    except requests.RequestException as e:
        logger.error(f"Search API request error: {e}")
        return JsonResponse({'error': 'Search service unavailable'}, status=502)
    except Exception as e:
        logger.error(f"Search API unexpected error: {str(e)}")
        return JsonResponse({'error': 'Search service unavailable'}, status=502)
    finally:
        # Ensure response is properly closed to prevent connection leaks
        if resp is not None:
            try:
                resp.close()
            except Exception:
                pass


def _handle_summary_request(request, document_id: str) -> JsonResponse:
    """
    Handle summary requests using POST with prompts from AIPromptConfig.
    Uses the same API pattern as AI organize.
    """
    # Derive tenant and dataroom from the authenticated user's active business profile
    user_bp = get_business_profile_for_user(request)
    if not user_bp or not getattr(user_bp, 'business_profile', None):
        return JsonResponse({'error': 'No active organization selected'}, status=403)

    # Get dataroom
    try:
        dataroom = user_bp.business_profile.dataroom
        if not dataroom:
            return JsonResponse({'error': 'Organization has no dataroom'}, status=404)
        dataroom_id = f"dataroom-{dataroom.id}"
    except Exception:
        return JsonResponse({'error': 'Organization has no dataroom'}, status=404)

    # Load prompt configuration from database
    prompt_config = _get_active_prompt_config('ai_summary')
    
    if not prompt_config:
        logger.warning("No committed prompt config found for ai_summary feature")
        return JsonResponse({'error': 'AI summary prompt not configured'}, status=500)
    
    # Fetch the document
    try:
        from core.models import Document
        document = Document.objects.get(id=document_id, dataroom=dataroom, is_folder=False, archived=False)
    except Document.DoesNotExist:
        return JsonResponse({'error': 'Document not found'}, status=404)
    
    # Check if document type is an image - don't send images to summary model
    if document.document_type and document.document_type.startswith('image/'):
        logger.info("Document %s is an image file type (%s), skipping summary extraction", 
                   document_id, document.document_type)
        return JsonResponse({
            'error': 'This file does not contain extractable text data. Summary is only available for text-based documents (PDF, DOCX, TXT). Image files cannot be summarized.'
        }, status=400)
    
    # Check if document has a version
    if not document.latest_version:
        return JsonResponse({'error': 'Document does not have a version available for summary'}, status=400)
    
    # Extract document content using the same approach as translate
    # If extraction fails, return error instead of sending gibberish
    try:
        document_content = extract_text_from_version(document.latest_version)
        # Limit content size to avoid token limits
        document_content = document_content[:5000] if len(document_content) > 5000 else document_content
    except DocumentTextExtractionError as exc:
        logger.warning("Text extraction failed for document %s: %s. Not sending summary to avoid gibberish.", 
                      document_id, exc)
        return JsonResponse({
            'error': 'This file does not contain extractable text data. Summary is only available for text-based documents (PDF, DOCX, TXT). This file type cannot be summarized.'
        }, status=400)
    except Exception as exc:
        logger.warning("Unexpected error extracting text from document %s: %s", document_id, exc)
        return JsonResponse({
            'error': 'Failed to extract text from document for summary'
        }, status=500)
    
    # Build prompts using the template
    system_prompt = prompt_config.system_prompt
    
    # Format system prompt - may not have placeholders
    try:
        system_prompt_formatted = system_prompt.format(
            stage='default',  # Summary doesn't need stage/funding_type but placeholder might exist
            funding_type='default',
        )
    except KeyError:
        # If no placeholders, use as-is
        system_prompt_formatted = system_prompt
    
    # Format user prompt with document name and content
    user_prompt_template = prompt_config.user_prompt_template
    try:
        user_prompt_formatted = user_prompt_template.format(
            document_name=document.document_name,
            document_content=document_content,
        )
    except KeyError as exc:
        logger.warning("User prompt template missing required placeholder: %s", exc)
        # Fallback: create a simple prompt
        user_prompt_formatted = f"Please provide a summary for the document '{document.document_name}'.\n\n{document_content}"
    
    # Truncate query to avoid AWS Bedrock 20000 character limit
    truncated_query = _truncate_rag_query(user_prompt_formatted)
    
    # Build POST request body (same format as AI organize)
    api_url = getattr(settings, 'RAG_SEARCH_API_URL', None)
    if not api_url:
        return JsonResponse({'error': 'RAG API not configured'}, status=500)
    
    request_body = {
        "q": truncated_query,
        "dataroom_id": dataroom_id,
        "system_prompt": system_prompt_formatted,
        "max_tokens": prompt_config.max_tokens,
        "temperature": prompt_config.temperature,
    }

    resp = None
    try:
        resp = requests.post(
            api_url,
            json=request_body,
            headers={"Content-Type": "application/json"},
            timeout=30
        )
        resp.raise_for_status()
        
        data = resp.json()
        
        # Extract response field - return the summary
        summary_text = data.get("response", "")
        if summary_text:
            citations = data.get('citations', [])
            
            # Enrich citations with document names (same logic as regular search)
            if citations:
                citations = _enrich_citations(citations, dataroom)
            
            # Return in the same format as the old GET API for backward compatibility
            return JsonResponse({
                'response': summary_text,
                'citations': citations
            }, safe=False)
        else:
            return JsonResponse({'error': 'No summary generated'}, status=500)
            
    except requests.Timeout as e:
        logger.error(f"Summary API timeout: {e}")
        return JsonResponse({'error': 'Summary service timeout'}, status=504)
    except requests.ConnectionError as e:
        logger.error(f"Summary API connection error: {e}")
        return JsonResponse({'error': 'Summary service unavailable'}, status=503)
    except requests.HTTPError as e:
        logger.error(f"Summary API HTTP error: {e} -> {getattr(e.response, 'text', '')}")
        status = e.response.status_code if e.response is not None else 502
        return JsonResponse({'error': 'Upstream summary service error'}, status=status)
    except requests.RequestException as e:
        logger.error(f"Summary API request error: {e}")
        return JsonResponse({'error': 'Summary service unavailable'}, status=502)
    except Exception as e:
        logger.error(f"Summary API unexpected error: {str(e)}")
        return JsonResponse({'error': 'Summary service unavailable'}, status=502)
    finally:
        # Ensure response is properly closed to prevent connection leaks
        if resp is not None:
            try:
                resp.close()
            except Exception:
                pass

