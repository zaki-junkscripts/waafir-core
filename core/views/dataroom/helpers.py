"""
Helper/utility functions for dataroom operations.
"""
import logging
from django.conf import settings
from core.models import Dataroom
from core.models.transaction.transaction_document import TransactionDocument

logger = logging.getLogger(__name__)


def get_document_transaction_links(document, document_id):
    """
    Get transaction links for a document.
    
    Args:
        document: The document object
        document_id: The document ID (for logging)
        
    Returns:
        list: A list of transaction links associated with the document
    """
    transaction_links = []
    
    transaction_documents = TransactionDocument.objects.filter(document=document).select_related('transaction')
    if transaction_documents.exists():
        for td in transaction_documents:
            try:
                transaction_links.append({
                    'transaction_id': str(td.transaction.id),
                    'transaction_name': f"Transaction {td.transaction.id} - {td.transaction.startup.company_name}",
                    'version': td.version
                })
            except Exception as e:
                logger.error(f"Error processing transaction link for document {document_id}: {str(e)}")
    
    return transaction_links


def ensure_dataroom_exists(business_profile):
    """Ensure a dataroom exists for the business profile (only for startups)"""
    # Investors should not have datarooms
    if business_profile.is_investor():
        raise ValueError(f"Cannot create dataroom for investor business profile: {business_profile.company_name}")
    
    try:
        return business_profile.dataroom
    except Dataroom.DoesNotExist:
        return Dataroom.objects.create(
            name=f"{business_profile.company_name}'s Dataroom",
            business_profile=business_profile
        )


def get_breadcrumbs(path):
    """Helper function to generate breadcrumb navigation"""
    if path == '/':
        return [('Root', '/')]
    
    parts = path.strip('/').split('/')
    breadcrumbs = [('Root', '/')]
    current_path = ''
    
    for part in parts:
        current_path += f'/{part}'
        breadcrumbs.append((part, current_path))
    
    return breadcrumbs


def get_breadcrumbs_by_folder(folder):
    """Generate breadcrumb navigation based on folder hierarchy and IDs using Google Drive-style URLs"""
    if not folder:
        return [('Root', '/dataroom/')]
    
    # Start with the current folder
    breadcrumbs = []
    current = folder
    
    # Build the breadcrumbs by traversing up the folder tree
    while current:
        # Add the current folder to the beginning of the list
        # Use Google Drive-style folder URL: /dataroom/folders/{id}/
        breadcrumbs.insert(0, (current.document_name, f'/dataroom/folders/{current.id}/'))
        
        # Get the parent folder
        current = current.parent
    
    # Add the root dataroom as the first breadcrumb
    breadcrumbs.insert(0, ('Dataroom', '/dataroom/'))
    
    return breadcrumbs


def determine_content_type(document):
    """Determine the content type for a document"""
    if document.document_type == 'application/pdf':
        return 'application/pdf'
    elif document.document_type.startswith('image/'):
        return document.document_type
    elif document.document_type == 'application/xlsx' or document.document_type == 'application/xls':
        return document.document_type
    else:
        return 'application/pdf'


def generate_secure_document_url(document_id):
    """Generate a secure document URL for OnlyOffice"""
    host = getattr(settings, 'ONLYOFFICE_PUBLIC_URL', None)
    return f"{host}/dataroom/document/{document_id}/get-file-securely"

