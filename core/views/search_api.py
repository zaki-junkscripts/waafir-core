import logging
import requests
from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.http import require_GET
from django.contrib.auth.decorators import login_required
from core.utils.profile_utils import get_business_profile_for_user


logger = logging.getLogger(__name__)


@login_required(login_url='login')
@require_GET
def search(request):
    """
    Proxy endpoint to call the external RAG search API.
    Accepts: q (required), dataroom_id (optional), tenant_id (optional)
    """
    query = request.GET.get('q', '').strip()
    if not query:
        return JsonResponse({'error': 'Missing required parameter: q'}, status=400)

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

    try:
        api_url = "https://vhzdwmnm4g.execute-api.us-east-1.amazonaws.com/search"
        
        # Add document_id if present
        document_id = request.GET.get('document_id')
        if document_id:
            params['document_id'] = document_id
            
        # Add type if present (e.g., 'summary')
        request_type = request.GET.get('type')
        if request_type:
            params['type'] = request_type
            
        logger.info(f"Search params: {params}")  # Debug logging

        resp = requests.get(api_url, params=params, timeout=20)
        resp.raise_for_status()
        
        data = resp.json()
        
        # Enrich citations with document names
        if 'citations' in data and isinstance(data['citations'], list):
            from core.models import DocumentVersion
            import os
            
            for citation in data['citations']:
                try:
                    uri = citation.get('uri', '')
                    if uri:
                        # Extract filename from URI (assuming it's the last part)
                        filename = os.path.basename(uri)
                        
                        # Find the document version with this filename in its path
                        # We use endswith because the stored path might be relative or absolute
                        doc_version = DocumentVersion.objects.filter(
                            document_path__endswith=filename
                        ).select_related('document').first()
                        
                        if doc_version and doc_version.document:
                            citation['source_name'] = doc_version.document.document_name
                        else:
                            # Fallback: try to match by source field if it looks like a filename
                            source = citation.get('source', '')
                            if source and source != filename:
                                doc_version = DocumentVersion.objects.filter(
                                    document_path__endswith=source
                                ).select_related('document').first()
                                if doc_version and doc_version.document:
                                    citation['source_name'] = doc_version.document.document_name
                except Exception as e:
                    logger.error(f"Error enriching citation: {e}")
                    
        return JsonResponse(data, safe=False)
    except requests.HTTPError as e:
        logger.error(f"Search API HTTP error: {e} -> {getattr(e.response, 'text', '')}")
        status = e.response.status_code if e.response is not None else 502
        return JsonResponse({'error': 'Upstream search service error'}, status=status)
    except Exception as e:
        logger.error(f"Search API unexpected error: {str(e)}")
        return JsonResponse({'error': 'Search service unavailable'}, status=502)


