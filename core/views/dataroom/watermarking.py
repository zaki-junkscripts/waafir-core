"""
Watermarking processing views.
These views handle document watermarking logic.
"""
import os
import tempfile
import logging
import requests

from django.conf import settings
from django.utils import timezone

from core.utils.s3_utils import (
    generate_presigned_url,
    upload_watermarked_pdf_to_s3,
    check_watermarked_pdf_exists_in_s3,
    get_watermarked_pdf_presigned_url,
    upload_watermarked_image_to_s3,
    check_watermarked_image_exists_in_s3,
    get_watermarked_image_presigned_url,
    get_watermarked_image_content_from_s3
)
from core.utils.watermark_utils import add_watermark_to_pdf, watermark_image
from core.utils.document_converter import convert_to_pdf
from core.utils.ip_utils import get_client_ip

logger = logging.getLogger(__name__)


def process_document_for_watermarking(document, document_version, request, cache_key=None):
    """
    Process a document for watermarking and return the watermarked content and URL.
    For both PDFs and images: Checks S3 first, if exists retrieves from there, otherwise processes and stores.
    
    Args:
        document: The document object
        document_version: The document version object
        request: The HTTP request object
        cache_key: Optional custom cache key (deprecated, kept for backward compatibility)
    
    Returns:
        tuple: (watermarked_content, watermarked_url, success, error_message)
    """
    try:
        # Check S3 first before processing (for both PDFs and images)
        if document.document_type.startswith('image/'):
            # For images: Check S3 first
            # Determine image format from document type
            image_format = 'jpg'  # Default
            if 'png' in document.document_type.lower():
                image_format = 'png'
            elif 'jpeg' in document.document_type.lower() or 'jpg' in document.document_type.lower():
                image_format = 'jpg'
            elif 'gif' in document.document_type.lower():
                image_format = 'gif'
            elif 'webp' in document.document_type.lower():
                image_format = 'webp'
            
            exists, s3_key = check_watermarked_image_exists_in_s3(
                document.id, 
                request.user.id, 
                image_format,
                version_number=document_version.version_number if document_version else None
            )
            
            if exists:
                # Watermarked image exists in S3, retrieve it
                logger.info(f"Watermarked image found in S3 for document {document.id}, user {request.user.id}, version {document_version.version_number if document_version else 'latest'}, retrieving from S3")
                
                # Generate presigned URL for S3
                url_success, presigned_url = get_watermarked_image_presigned_url(
                    document.id,
                    request.user.id,
                    image_format,
                    version_number=document_version.version_number if document_version else None,
                    expiration=getattr(settings, 'S3_PRESIGNED_URL_EXPIRATION', 3600)  # Default 1 hour
                )
                
                if url_success:
                    # Download the watermarked image from S3
                    try:
                        s3_response = requests.get(presigned_url)
                        s3_response.raise_for_status()
                        watermarked_content = s3_response.content
                        
                        if len(watermarked_content) == 0:
                            logger.warning(f"Watermarked image from S3 is empty for document {document.id}, will reprocess")
                            # Fall through to processing
                        else:
                            logger.info(f"Successfully retrieved watermarked image from S3 for document {document.id}, user {request.user.id}")
                            return watermarked_content, presigned_url, True, None
                    except requests.exceptions.RequestException as e:
                        logger.warning(f"Failed to retrieve watermarked image from S3 for document {document.id}: {str(e)}, will reprocess")
                        # Fall through to processing
                else:
                    logger.warning(f"Failed to generate presigned URL for existing S3 image: {presigned_url}, will reprocess")
                    # Fall through to processing
        else:
            # For PDFs: Check S3 first before processing
            exists, s3_key = check_watermarked_pdf_exists_in_s3(
                document.id, 
                request.user.id,
                version_number=document_version.version_number if document_version else None
            )
            
            if exists:
                # Watermarked PDF exists in S3, retrieve it
                logger.info(f"Watermarked PDF found in S3 for document {document.id}, user {request.user.id}, version {document_version.version_number if document_version else 'latest'}, retrieving from S3")
                
                # Generate presigned URL for S3
                url_success, presigned_url = get_watermarked_pdf_presigned_url(
                    document.id,
                    request.user.id,
                    version_number=document_version.version_number if document_version else None,
                    expiration=getattr(settings, 'S3_PRESIGNED_URL_EXPIRATION', 3600)  # Default 1 hour
                )
                
                if url_success:
                    # Download the watermarked PDF from S3
                    try:
                        s3_response = requests.get(presigned_url)
                        s3_response.raise_for_status()
                        watermarked_content = s3_response.content
                        
                        if len(watermarked_content) == 0:
                            logger.warning(f"Watermarked PDF from S3 is empty for document {document.id}, will reprocess")
                            # Fall through to processing
                        else:
                            logger.info(f"Successfully retrieved watermarked PDF from S3 for document {document.id}, user {request.user.id}")
                            return watermarked_content, presigned_url, True, None
                    except requests.exceptions.RequestException as e:
                        logger.warning(f"Failed to retrieve watermarked PDF from S3 for document {document.id}: {str(e)}, will reprocess")
                        # Fall through to processing
                else:
                    logger.warning(f"Failed to generate presigned URL for existing S3 file: {presigned_url}, will reprocess")
                    # Fall through to processing
        
        # If not found in S3, process normally
        # Generate presigned URL for the document version
        s3_expiration = getattr(settings, 'S3_PRESIGNED_URL_EXPIRATION', 3600)  # Default 1 hour
        success, download_url = generate_presigned_url(
            document_version.document_path,
            expiration=s3_expiration,
            file_name=document.document_name
        )
        
        if not success:
            logger.error(f"Failed to generate presigned URL for document {document.id}")
            return None, None, False, "Failed to generate document URL"
        
        # Download content
        try:
            response = requests.get(download_url)
            response.raise_for_status()
            content_size = len(response.content)
            
            if content_size == 0:
                raise Exception("Downloaded content is empty")
                
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to download document {document.id} from S3: {str(e)}")
            return None, None, False, f"Failed to download document: {str(e)}"
        
        # Process based on document type
        if document.document_type.startswith('image/'):
            # Handle images
            user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
            if not user_business_profile:
                logger.error(f"No business profile found for user {request.user.id}")
                return None, None, False, "User business profile not found"
                
            user_info = {
                'name': f"{request.user.first_name} {request.user.last_name}",
                'email': request.user.email,
                'company': user_business_profile.business_profile.company_name if user_business_profile else '',
                'access_time': timezone.now().strftime('%Y-%m-%d %H:%M:%S'),
                'ip': get_client_ip(request)
            }
            
            try:
                watermarked_content = watermark_image(response.content, user_info)
            except Exception as e:
                logger.error(f"Failed to watermark image for document {document.id}: {str(e)}")
                return None, None, False, f"Failed to watermark image: {str(e)}"
        else:
            # Handle documents (PDF, DOCX, etc.)
            try:
                # Create temp files
                file_ext = '.pdf' if document.document_type == 'application/pdf' else '.tmp'
                temp_original = tempfile.NamedTemporaryFile(delete=False, suffix=file_ext)
                temp_watermarked = tempfile.NamedTemporaryFile(delete=False, suffix='.pdf')
                
                # Save original file
                temp_original.write(response.content)
                temp_original.close()
                
                # Convert to PDF if not already PDF
                if document.document_type != 'application/pdf':
                    try:
                        pdf_path = convert_to_pdf(temp_original.name)
                        if not os.path.exists(pdf_path):
                            raise Exception(f"PDF conversion failed - output file not found at {pdf_path}")
                    except Exception as e:
                        logger.error(f"Failed to convert document {document.id} to PDF: {str(e)}")
                        return None, None, False, f"PDF conversion failed: {str(e)}"
                else:
                    pdf_path = temp_original.name
                
                # Add watermark
                user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
                if not user_business_profile:
                    logger.error(f"No business profile found for user {request.user.id}")
                    return None, None, False, "User business profile not found"
                    
                user_info = {
                    'name': f"{request.user.first_name} {request.user.last_name}",
                    'email': request.user.email,
                    'company': user_business_profile.business_profile.company_name if user_business_profile else '',
                    'access_time': timezone.now().strftime('%Y-%m-%d %H:%M:%S'),
                    'ip': get_client_ip(request)
                }
                
                try:
                    watermarked_path = add_watermark_to_pdf(
                        pdf_path,
                        "CONFIDENTIAL",
                        user_info,
                        temp_watermarked.name
                    )
                    if not os.path.exists(watermarked_path):
                        raise Exception(f"Watermarked PDF not found at {watermarked_path}")
                except Exception as e:
                    logger.error(f"Failed to add watermark to PDF for document {document.id}: {str(e)}")
                    return None, None, False, f"Failed to add watermark: {str(e)}"
                
                # Read watermarked content
                try:
                    with open(watermarked_path, 'rb') as f:
                        watermarked_content = f.read()
                        if len(watermarked_content) == 0:
                            raise Exception("Watermarked content is empty")
                except Exception as e:
                    logger.error(f"Failed to read watermarked content for document {document.id}: {str(e)}")
                    return None, None, False, f"Failed to read watermarked content: {str(e)}"
            except Exception as e:
                logger.error(f"Error in document processing for {document.id}: {str(e)}")
                return None, None, False, str(e)
            finally:
                # Clean up temp files for documents
                try:
                    if os.path.exists(temp_original.name):
                        os.unlink(temp_original.name)
                    if document.document_type != 'application/pdf' and 'pdf_path' in locals() and os.path.exists(pdf_path):
                        os.unlink(pdf_path)
                    if os.path.exists(temp_watermarked.name):
                        os.unlink(temp_watermarked.name)        
                except Exception as e:
                    logger.error(f"Error cleaning up temporary files for document {document.id}: {str(e)}")
        
        # Store watermarked content based on document type
        try:
            if not watermarked_content:
                raise Exception("No watermarked content to store")
            
            # For both PDFs and images: Store in S3
            if document.document_type.startswith('image/'):
                # Images: Store in S3 (same as PDFs)
                # Determine image format from document type
                image_format = 'jpg'  # Default
                if 'png' in document.document_type.lower():
                    image_format = 'png'
                elif 'jpeg' in document.document_type.lower() or 'jpg' in document.document_type.lower():
                    image_format = 'jpg'
                elif 'gif' in document.document_type.lower():
                    image_format = 'gif'
                elif 'webp' in document.document_type.lower():
                    image_format = 'webp'
                
                success, s3_key = upload_watermarked_image_to_s3(
                    watermarked_content,
                    document.id,
                    request.user.id,
                    image_format,
                    version_number=document_version.version_number if document_version else None
                )
                
                if not success:
                    raise Exception(f"Failed to upload watermarked image to S3: {s3_key}")
                
                # Generate presigned URL for S3
                url_success, presigned_url = get_watermarked_image_presigned_url(
                    document.id,
                    request.user.id,
                    image_format,
                    version_number=document_version.version_number if document_version else None,
                    expiration=getattr(settings, 'S3_PRESIGNED_URL_EXPIRATION', 3600)  # Default 1 hour
                )
                
                if not url_success:
                    raise Exception(f"Failed to generate presigned URL: {presigned_url}")
                
                watermarked_url = presigned_url
                logger.info(f"Successfully stored watermarked image in S3 for document {document.id}, user {request.user.id}")
            else:
                # PDFs: Store in S3
                success, s3_key = upload_watermarked_pdf_to_s3(
                    watermarked_content,
                    document.id,
                    request.user.id,
                    version_number=document_version.version_number if document_version else None
                )
                
                if not success:
                    raise Exception(f"Failed to upload watermarked PDF to S3: {s3_key}")
                
                # Generate presigned URL for S3
                url_success, presigned_url = get_watermarked_pdf_presigned_url(
                    document.id,
                    request.user.id,
                    version_number=document_version.version_number if document_version else None,
                    expiration=getattr(settings, 'S3_PRESIGNED_URL_EXPIRATION', 3600)  # Default 1 hour
                )
                
                if not url_success:
                    raise Exception(f"Failed to generate presigned URL: {presigned_url}")
                
                watermarked_url = presigned_url
                logger.info(f"Successfully stored watermarked PDF in S3 for document {document.id}, user {request.user.id}")
        except Exception as e:
            logger.error(f"Failed to store watermarked content for document {document.id}: {str(e)}")
            return None, None, False, f"Failed to store watermarked content: {str(e)}"
        
        return watermarked_content, watermarked_url, True, None
        
    except Exception as e:
        logger.error(f"Error in watermarking process for document {document.id}: {str(e)}")
        return None, None, False, str(e)

