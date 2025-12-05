"""
Transaction-related operations views.
These views handle updating transaction document references.
"""
from django.http import JsonResponse
import logging

from core.models import Document, DocumentAccess
from core.models.transaction.transaction_document import TransactionDocument
from core.permissions import can_modify_documents

logger = logging.getLogger(__name__)


def update_transactions(request):
    """Update transaction document references without requiring a new file upload"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    # Get document ID
    document_id = request.POST.get('document_id')
    if not document_id:
        return JsonResponse({'error': 'Document ID is required'}, status=400)
    
    # Get the document
    try:
        document = Document.objects.get(id=document_id)
    except Document.DoesNotExist:
        return JsonResponse({'error': 'Document not found'}, status=404)
    
    # Check permissions
    is_owner = document.owner == request.user
    has_direct_access = DocumentAccess.objects.filter(
        document=document,
        access_granted_user=request.user,
        can_edit=True
    ).exists()
    
    has_role_permission = can_modify_documents(request.user, document.dataroom.business_profile)
    
    if not (is_owner or has_direct_access or has_role_permission):
        return JsonResponse({'error': 'You do not have permission to update this document'}, status=403)
    
    # Get update type
    update_type = request.POST.get('update_type', 'none')
    
    # If update type is none, just return success
    if update_type == 'none':
        return JsonResponse({'success': True, 'message': 'No transactions were updated'})
    
    # Get the latest version
    latest_version = document.latest_version
    if not latest_version:
        return JsonResponse({'error': 'Document has no versions'}, status=400)
    
    # Get transaction documents
    transaction_documents = TransactionDocument.objects.filter(document=document)
    if not transaction_documents.exists():
        return JsonResponse({'success': True, 'message': 'No transactions found for this document'})
    
    try:
        # Update based on update type
        if update_type == 'all':
            # Update all transaction documents with latest version
            updated_count = transaction_documents.update(version=latest_version.version_number)
            return JsonResponse({
                'success': True, 
                'message': f'Updated version for {updated_count} transaction documents'
            })
        elif update_type == 'selected':
            # Update only selected transactions
            selected_transaction_ids = request.POST.getlist('selected_transactions[]')
            if not selected_transaction_ids:
                return JsonResponse({'error': 'No transactions selected'}, status=400)
            
            # Update only the selected transaction documents
            updated_count = transaction_documents.filter(
                transaction_id__in=selected_transaction_ids
            ).update(version=latest_version.version_number)
            
            return JsonResponse({
                'success': True, 
                'message': f'Updated version for {updated_count} transaction documents'
            })
        else:
            return JsonResponse({'error': f'Invalid update type: {update_type}'}, status=400)
    except Exception as e:
        logger.error(f"Error updating transaction documents: {str(e)}")
        return JsonResponse({'error': f'Error updating transaction documents: {str(e)}'}, status=500)

