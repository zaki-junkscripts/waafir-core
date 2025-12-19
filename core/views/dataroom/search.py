"""
Search functionality views.
These views handle searching for active and archived documents in the dataroom.
"""
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.db.models import Q, Exists, OuterRef, Case, When, Value, BooleanField, F, CharField
from django.conf import settings
import logging

from core.models import Document, DocumentAccess, Favorite
from core.utils.validators import validate_and_sanitize_search_query
from core.utils.s3_utils import generate_presigned_url
from core.utils.profile_utils import get_active_business_profile

logger = logging.getLogger(__name__)


@login_required(login_url='login')
def search_documents(request):
    """Search for documents in the dataroom"""
    try:
        query = request.GET.get('q', '')
        # Check if filtering by favorites only
        favorites_only = request.GET.get('favorites_only', 'false').lower() == 'true'
        
        # Validate and sanitize the search query
        sanitized_query, error = validate_and_sanitize_search_query(query)
        if error:
            return JsonResponse({'error': error}, status=400)
        
        query = sanitized_query
        
        user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
        if not user_business_profile:
            return JsonResponse({'error': 'No business profile found'}, status=404)
        
        business_profile = user_business_profile.business_profile
        
        # Check if dataroom exists
        if not hasattr(business_profile, 'dataroom') or not business_profile.dataroom:
            return JsonResponse({'error': 'No dataroom found'}, status=404)
        
        dataroom = business_profile.dataroom
        
        # Handle empty query
        if not query or not query.strip():
            return JsonResponse({
                'results': [],
                'total_count': 0,
                'query': query
            })
        
        # Split query into terms for more precise searching
        search_terms = query.lower().split()
        
        # Build complex Q object for searching
        search_query = Q()
        for term in search_terms:
            if term:  # Skip empty terms
                term_query = (
                    Q(document_name__icontains=term) |
                    Q(document_path__icontains=term) |
                    Q(document_type__icontains=term) |
                    Q(parent__document_name__icontains=term)  # Search in parent folder names
                )
                search_query &= term_query  # Use AND between terms
        
        # If no valid search terms, return empty results
        if not search_query:
            return JsonResponse({
                'results': [],
                'total_count': 0,
                'query': query
            })
        
        # Build base filter
        base_filter = Q(dataroom=dataroom) & search_query & Q(archived=False)  # Exclude archived files from regular search
        
        # If filtering by favorites only, add favorite filter
        if favorites_only:
            base_filter &= Q(favorited_by__user=request.user, favorited_by__business_profile=business_profile)
        
        # Search in document names, paths, and consider document type
        documents = Document.objects.filter(base_filter).select_related(
            'latest_version',
            'owner',
            'parent'  # Include parent for showing full path
        ).prefetch_related(
            'children'  # Prefetch children for better performance
        ).annotate(
            is_favorite=Exists(
                Favorite.objects.filter(
                    user=request.user,
                    document=OuterRef('pk'),
                    business_profile=business_profile
                )
            ),
            can_edit=Q(
                owner=request.user
            ) | Exists(
                DocumentAccess.objects.filter(
                    document=OuterRef('pk'),
                    access_granted_user=request.user,
                    can_edit=True
                )
            ),
            can_download=Q(
                owner=request.user
            ) | Exists(
                DocumentAccess.objects.filter(
                    document=OuterRef('pk'),
                    access_granted_user=request.user,
                    can_download=True
                )
            )
        ).order_by('-updated_at')
        
        # Get preview URLs for documents
        results = []
        for doc in documents:
            try:
                # Build full path and collect folder hierarchy
                path_parts = []
                folder_hierarchy = []  # Store folder objects for navigation
                current = doc
                while current:
                    path_parts.insert(0, current.document_name)
                    if current.parent:  # Don't include the current item itself in folder hierarchy
                        folder_hierarchy.insert(0, {
                            'id': str(current.parent.id),
                            'name': current.parent.document_name
                        })
                    current = current.parent
                full_path = ' / '.join(path_parts)
                
                # Build parent path (excluding current item name)
                parent_path_parts = path_parts[:-1]  # Exclude the current item name
                parent_path = ' / '.join(parent_path_parts) if parent_path_parts else 'Root'
                
                # Get direct parent folder ID for navigation
                parent_folder_id = str(doc.parent.id) if doc.parent else None
                
                preview_url = None
                if doc.latest_version and not doc.is_folder:
                    try:
                        s3_expiration = getattr(settings, 'S3_PRESIGNED_URL_EXPIRATION', 3600)  # Default 1 hour
                        success, result = generate_presigned_url(
                            doc.latest_version.document_path,
                            expiration=s3_expiration,
                            file_name=doc.document_name
                        )
                        if success:
                            preview_url = result
                    except Exception as e:
                        logger.warning(f"Failed to generate presigned URL for document {doc.id}: {str(e)}")
                
                # Safely get owner name
                owner_name = "Unknown"
                if doc.owner:
                    try:
                        owner_name = f"{doc.owner.first_name or ''} {doc.owner.last_name or ''}".strip() or doc.owner.email or "Unknown"
                    except:
                        owner_name = str(doc.owner) if doc.owner else "Unknown"
                
                results.append({
                    'id': str(doc.id),
                    'name': doc.document_name,
                    'path': full_path,
                    'parent_path': parent_path,
                    'parent_folder_id': parent_folder_id,
                    'folder_hierarchy': folder_hierarchy,
                    'type': doc.document_type or '',
                    'size': doc.size or 0,
                    'is_folder': doc.is_folder,
                    'icon_class': getattr(doc, 'icon_class', 'assets/images/new-icons/select-file.svg'),
                    'owner': owner_name,
                    'version': doc.current_version if hasattr(doc, 'current_version') else (doc.latest_version.version_number if doc.latest_version else 1),
                    'last_modified': doc.updated_at.isoformat() if doc.updated_at else None,
                    'preview_url': preview_url if not doc.is_folder else None,
                    'is_favorite': doc.is_favorite if hasattr(doc, 'is_favorite') else False,
                    'can_edit': doc.can_edit if hasattr(doc, 'can_edit') else False,
                    'can_download': doc.can_download if hasattr(doc, 'can_download') else False,
                    'children_count': doc.children.count() if doc.is_folder else None
                })
            except Exception as e:
                logger.error(f"Error processing document {doc.id} in search results: {str(e)}")
                continue
        
        return JsonResponse({
            'results': results,
            'total_count': len(results),
            'query': query
        })
    except Exception as e:
        logger.exception(f"Error in search_documents: {str(e)}")
        return JsonResponse({'error': 'An error occurred while searching'}, status=500)


@login_required(login_url='login')
def search_archived_documents(request):
    """Search for archived documents in the dataroom"""
    try:
        query = request.GET.get('q', '')
        
        # Validate and sanitize the search query
        sanitized_query, error = validate_and_sanitize_search_query(query)
        if error:
            return JsonResponse({'error': error}, status=400)
        
        query = sanitized_query
        
        user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
        if not user_business_profile:
            return JsonResponse({'error': 'No business profile found'}, status=404)
        
        business_profile = user_business_profile.business_profile
        
        # Check if dataroom exists
        if not hasattr(business_profile, 'dataroom') or not business_profile.dataroom:
            return JsonResponse({'error': 'No dataroom found'}, status=404)
        
        dataroom = business_profile.dataroom
        
        # Handle empty query
        if not query or not query.strip():
            return JsonResponse({
                'results': [],
                'total_count': 0,
                'query': query
            })
        
        # Split query into terms for more precise searching
        search_terms = query.lower().split()
        
        # Build complex Q object for searching
        search_query = Q()
        for term in search_terms:
            if term:  # Skip empty terms
                term_query = (
                    Q(document_name__icontains=term) |
                    Q(document_path__icontains=term) |
                    Q(document_type__icontains=term) |
                    Q(parent__document_name__icontains=term)  # Search in parent folder names
                )
                search_query &= term_query  # Use AND between terms
        
        # If no valid search terms, return empty results
        if not search_query:
            return JsonResponse({
                'results': [],
                'total_count': 0,
                'query': query
            })
        
        # Search in archived documents only
        documents = Document.objects.filter(
            Q(dataroom=dataroom) & search_query & Q(archived=True)  # Only include archived files
        ).select_related(
            'latest_version',
            'owner',
            'parent'  # Include parent for showing full path
        ).prefetch_related(
            'children'  # Prefetch children for better performance
        ).annotate(
            is_favorite=Exists(
                Favorite.objects.filter(
                    user=request.user,
                    document=OuterRef('pk'),
                    business_profile=business_profile
                )
            ),
            can_edit=Q(
                owner=request.user
            ) | Exists(
                DocumentAccess.objects.filter(
                    document=OuterRef('pk'),
                    access_granted_user=request.user,
                    can_edit=True
                )
            ),
            parent_folder_name=Case(
                When(parent__isnull=True, then=Value('Root')),
                default=F('parent__document_name'),
                output_field=CharField()
            ),
            parent_folder_archived=Case(
                When(parent__isnull=True, then=Value(False)),
                default=F('parent__archived'),
                output_field=BooleanField()
            )
        ).order_by('-updated_at')
        
        # Get results with additional context
        results = []
        for doc in documents:
            try:
                # Build full path and collect folder hierarchy
                path_parts = []
                folder_hierarchy = []  # Store folder objects for navigation
                current = doc
                while current:
                    path_parts.insert(0, current.document_name)
                    if current.parent:  # Don't include the current item itself in folder hierarchy
                        folder_hierarchy.insert(0, {
                            'id': str(current.parent.id),
                            'name': current.parent.document_name
                        })
                    current = current.parent
                full_path = ' / '.join(path_parts)
                
                # Build parent path (excluding current item name)
                parent_path_parts = path_parts[:-1]  # Exclude the current item name
                parent_path = ' / '.join(parent_path_parts) if parent_path_parts else 'Root'
                
                # Get direct parent folder ID for navigation
                parent_folder_id = str(doc.parent.id) if doc.parent else None
                
                # Safely get owner name
                owner_name = "Unknown"
                if doc.owner:
                    try:
                        owner_name = f"{doc.owner.first_name or ''} {doc.owner.last_name or ''}".strip() or doc.owner.email or "Unknown"
                    except:
                        owner_name = str(doc.owner) if doc.owner else "Unknown"
                
                results.append({
                    'id': str(doc.id),
                    'name': doc.document_name,
                    'path': full_path,
                    'parent_path': parent_path,
                    'parent_folder_id': parent_folder_id,
                    'folder_hierarchy': folder_hierarchy,
                    'type': doc.document_type or '',
                    'size': doc.size or 0,
                    'is_folder': doc.is_folder,
                    'icon_class': getattr(doc, 'icon_class', 'assets/images/new-icons/select-file.svg'),
                    'owner': owner_name,
                    'version': doc.current_version if hasattr(doc, 'current_version') else (doc.latest_version.version_number if doc.latest_version else 1),
                    'last_modified': doc.updated_at.isoformat() if doc.updated_at else None,
                    'is_favorite': doc.is_favorite if hasattr(doc, 'is_favorite') else False,
                    'can_edit': doc.can_edit if hasattr(doc, 'can_edit') else False,
                    'children_count': doc.children.count() if doc.is_folder else None,
                    'parent_folder_name': doc.parent_folder_name if hasattr(doc, 'parent_folder_name') else (doc.parent.document_name if doc.parent else 'Root'),
                    'parent_folder_archived': doc.parent_folder_archived if hasattr(doc, 'parent_folder_archived') else (doc.parent.archived if doc.parent else False),
                    'parent_exists': not (doc.parent_folder_archived if hasattr(doc, 'parent_folder_archived') else (doc.parent.archived if doc.parent else False)) if doc.parent else True
                })
            except Exception as e:
                logger.error(f"Error processing archived document {doc.id} in search results: {str(e)}")
                continue
        
        return JsonResponse({
            'results': results,
            'total_count': len(results),
            'query': query
        })
    except Exception as e:
        logger.exception(f"Error in search_archived_documents: {str(e)}")
        return JsonResponse({'error': 'An error occurred while searching archived documents'}, status=500)
