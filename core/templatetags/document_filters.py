from django import template
from django.template.defaultfilters import stringfilter
from operator import attrgetter
from core.utils.s3_utils import get_presigned_document_url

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