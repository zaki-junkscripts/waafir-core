"""
Favorites management views.
These views handle toggling favorite status and retrieving user's favorite documents.
"""
from django.shortcuts import get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_POST
import json
import logging

from core.models import Document, Favorite
from core.models.user_business_profile import UserBusinessProfile
from core.utils.profile_utils import get_active_business_profile

logger = logging.getLogger(__name__)


@login_required(login_url='login')
def toggle_favorite(request, document_id):
    """Toggle favorite status for a document"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    document = get_object_or_404(Document, id=document_id)
    
    # Get active business profile
    user_business_profile = get_active_business_profile(request)
    if not user_business_profile:
        return JsonResponse({'error': 'No active business profile'}, status=400)
    
    business_profile = user_business_profile.business_profile
    
    # Ensure document belongs to the same business profile
    if document.dataroom.business_profile != business_profile:
        return JsonResponse({'error': 'Document does not belong to active organization'}, status=403)
    
    # Toggle favorite status
    favorite, created = Favorite.objects.get_or_create(
        user=request.user,
        document=document,
        business_profile=business_profile,
        defaults={'created_at': timezone.now()}
    )
    
    if not created:
        favorite.delete()
    
    return JsonResponse({
        'is_favorite': created
    })


@login_required(login_url='login')
def get_favorites(request):
    """Get user's favorite documents for the active business profile"""
    # Get active business profile
    user_business_profile = get_active_business_profile(request)
    if not user_business_profile:
        return JsonResponse({'error': 'No active business profile'}, status=400)
    
    business_profile = user_business_profile.business_profile
    
    # Get favorites filtered by business profile
    favorites = Document.objects.filter(
        favorited_by__user=request.user,
        favorited_by__business_profile=business_profile,
        archived=False  # Only include non-archived documents
    ).select_related('latest_version', 'owner')
    
    favorites_data = [{
        'id': str(doc.id),
        'document_name': doc.document_name,
        'document_type': doc.document_type,
        'document_path': doc.document_path,
        'icon_class': doc.icon_class,
        'size': doc.size,
        'version': doc.current_version,
        'last_modified': doc.updated_at.isoformat() if doc.updated_at else None,
        'owner': f"{doc.owner.first_name} {doc.owner.last_name}"
    } for doc in favorites]
    
    return JsonResponse({
        'favorites': favorites_data
    })


@require_POST
@login_required(login_url='login')
def bulk_toggle_favorite(request):
    try:
        data = json.loads(request.body)
        document_ids = data.get('document_ids', [])
        is_favorite = data.get('is_favorite', False)
        
        # Get active business profile from session
        active_profile_id = request.session.get('active_business_profile_id')
        if not active_profile_id:
            return JsonResponse({'success': False, 'error': 'No active business profile'})
            
        user_business_profile = UserBusinessProfile.objects.select_related('business_profile').filter(
            id=active_profile_id,
            user=request.user
        ).first()
        
        if not user_business_profile:
            return JsonResponse({'success': False, 'error': 'Invalid business profile'})
        
        # Get documents that user has access to, excluding folders
        documents = Document.objects.filter(
            id__in=document_ids,
            dataroom__business_profile=user_business_profile.business_profile,
            is_folder=False  # Exclude folders
        )
        
        # Check if any folders were attempted to be favorited
        folder_count = Document.objects.filter(
            id__in=document_ids,
            is_folder=True
        ).count()
        
        if folder_count > 0:
            return JsonResponse({
                'success': False, 
                'error': 'Folders cannot be marked as favorites. Please select only documents.'
            })
        
        if not documents.exists():
            return JsonResponse({
                'success': False,
                'error': 'No valid documents selected for favorite action'
            })
        
        # Toggle favorites
        business_profile = user_business_profile.business_profile
        if is_favorite:
            # Add to favorites
            for document in documents:
                Favorite.objects.get_or_create(
                    user=request.user,
                    document=document,
                    business_profile=business_profile
                )
        else:
            # Remove from favorites
            Favorite.objects.filter(
                user=request.user,
                document__in=documents,
                business_profile=business_profile
            ).delete()
        
        return JsonResponse({'success': True})
    except Exception as e:
        logger.error(f"Error in bulk_toggle_favorite: {str(e)}")
        return JsonResponse({'success': False, 'error': str(e)})

