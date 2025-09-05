from django.shortcuts import render, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import Http404
from core.models import Document, DocumentVersion


@login_required(login_url='login')
def document_compare_view(request):
    """
    View for comparing two versions of a document.
    This view expects two query parameters:
    - archived_id: ID of the archived document version
    - current_id: ID of the current document version
    """
    archived_id = request.GET.get('archived_id')
    current_id = request.GET.get('current_id')
    
    if not archived_id or not current_id:
        raise Http404("Missing document IDs for comparison")
    
    # Get the documents
    archived_doc = get_object_or_404(Document, id=archived_id)
    current_doc = get_object_or_404(Document, id=current_id)
    
    # Get document versions if they exist
    archived_version = archived_doc.latest_version
    current_version = current_doc.latest_version
    
    # Check permissions - user should have access to both documents
    if not (archived_doc.dataroom.is_accessible_by(request.user) and 
            current_doc.dataroom.is_accessible_by(request.user)):
        raise Http404("You don't have permission to access these documents")
    
    context = {
        'archived_document': archived_doc,
        'current_document': current_doc,
        'archived_version': archived_version,
        'current_version': current_version,
    }
    
    return render(request, 'dataroom/document_compare.html', context) 