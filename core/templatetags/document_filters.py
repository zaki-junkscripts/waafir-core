from django import template
from django.template.defaultfilters import stringfilter
from operator import attrgetter
from core.utils.s3_utils import get_presigned_document_url
from core.utils.document_utils import get_document_icon_class as get_icon_class

register = template.Library()

@register.filter
def filter_folders(documents, current_folder):
    """Filter documents to get only folders in the current folder"""
    return [doc for doc in documents if doc.document.is_folder and doc.document.parent == current_folder]

@register.filter
def filter_files(documents, current_folder):
    """Filter documents to get only files in the current folder"""
    return [doc for doc in documents if not doc.document.is_folder and doc.document.parent == current_folder]

@register.filter
def filter_by_parent(documents, parent_folder):
    """Filter documents to get all items (files and folders) in the given folder"""
    return [doc for doc in documents if doc.document.parent == parent_folder]

@register.filter
def count_pending_invitations(permissions):
    """Count the number of pending invitations"""
    return len([p for p in permissions if not p.invitation_accepted])

@register.filter
def count_accepted_invitations(permissions):
    """Count the number of accepted invitations"""
    return len([p for p in permissions if p.invitation_accepted])

@register.filter(name='presigned_url')
def presigned_url(url):
    """Convert an S3 URL to a presigned URL with proper content type"""
    if not url:
        return ""
    
    return get_presigned_document_url(url)

@register.filter(name='get_document_icon_class')
def get_document_icon_class(document):
    """Return the appropriate Bootstrap icon class based on document type"""
    if not document:
        return "bi bi-file"
    
    return get_icon_class(
        is_folder=document.is_folder,
        document_type=document.document_type,
        document_name=document.document_name
    )

@register.filter
def sort_folders_alphabetically(documents):
    """Sort TransactionDocument objects by document name alphabetically (folders only)"""
    if not documents:
        return []
    # Filter to get only folders and sort by document_name
    folders = [doc for doc in documents if doc.document.is_folder]
    return sorted(folders, key=lambda x: x.document.document_name.lower()) 