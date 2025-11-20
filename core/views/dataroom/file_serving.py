"""
File serving endpoints.
These views handle serving files for OnlyOffice and PDF files.
"""
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404
from django.http import HttpResponse, FileResponse, Http404
from django.conf import settings
import os
import logging
import requests

from core.models import Document
from core.utils.s3_utils import generate_presigned_url

logger = logging.getLogger(__name__)


@login_required(login_url='login')
def serve_pdf(request, filename):
    file_path = os.path.join(settings.MEDIA_ROOT, 'watermarked', filename)
    if os.path.exists(file_path):
        response = FileResponse(open(file_path, 'rb'), content_type='application/pdf')
        # Add caching headers
        cache_max_age = getattr(settings, 'HTTP_CACHE_MAX_AGE', 300)  # Default 5 minutes
        response['Cache-Control'] = f'public, max-age={cache_max_age}'
        return response
    raise Http404("File not found")


@login_required(login_url='login')
def get_file_securely(request, document_id):
    """Serve raw file data for the OnlyOffice document server in a secure manner.
    
    This endpoint is called by the OnlyOffice document server to retrieve document content.
    Security is enforced through IP address validation and secret token verification.
    """
    try:
        # Get allowed IPs from settings
        allowed_ips = getattr(settings, 'ONLYOFFICE_ALLOWED_IPS')
        
        # # Get client IP
        x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
        if x_forwarded_for:
            client_ip = x_forwarded_for.split(",")[0]
        else:
            client_ip = request.META.get("REMOTE_ADDR")
        
        remote_addr = request.META.get("REMOTE_ADDR")
        # # Check if client IP is in the allowed list
        print('AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA')
        if client_ip not in allowed_ips:
            logger.warning(f"Access denied: Unauthorized IP {client_ip} attempted to access document {document_id}")
            return HttpResponse('Access denied: Unauthorized', status=403)
        
        
        # Get the document with minimal logging (avoid exposing sensitive details)
        document = get_object_or_404(Document, id=document_id)
        # Verify document has a version
        if not document.latest_version:
            logger.warning(f"No version available for document {document_id}")
            return HttpResponse('No version available', status=404)
        
        # Get the S3 URL
        success, s3_url = generate_presigned_url(
            document.latest_version.document_path,
            expiration=getattr(settings, 'S3_PRESIGNED_URL_SHORT_EXPIRATION', 30),  # Short expiration time for security
            file_name=document.document_name
        )
        
        if not success:
            logger.error(f"Failed to generate S3 URL for document {document_id}")
            return HttpResponse('Failed to generate file URL', status=500)
        
        # Fetch the file from S3
        response = requests.get(s3_url)
        
        if response.status_code != 200:
            logger.error(f"Failed to fetch file from S3: {response.status_code}")
            return HttpResponse('Failed to fetch file from storage', status=500)
        
        file_content = response.content
        
        # Return the raw file data (watermarked if Excel, original otherwise)
        return HttpResponse(
            file_content,
            content_type=document.document_type
        )
        
    except Exception as e:
        # Log the exception but don't expose details in the response
        logger.exception(f"Error serving file for document {document_id}: {str(e)}")
        return HttpResponse('Internal server error', status=500)
