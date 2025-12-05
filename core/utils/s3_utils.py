import os
import uuid
from django.conf import settings
import boto3
from botocore.exceptions import ClientError
from botocore.config import Config
import logging
from urllib.parse import quote

logger = logging.getLogger(__name__)

def get_s3_client():
    """Get configured S3 client
    Uses IAM role credentials if AWS_ACCESS_KEY_ID is not set (ECS environment)
    """
    client_kwargs = {
        'region_name': settings.AWS_S3_REGION_NAME
    }
    # Only provide credentials if they are set (for local dev)
    # In ECS, boto3 will automatically use the IAM role
    if settings.AWS_ACCESS_KEY_ID and settings.AWS_SECRET_ACCESS_KEY:
        client_kwargs['aws_access_key_id'] = settings.AWS_ACCESS_KEY_ID
        client_kwargs['aws_secret_access_key'] = settings.AWS_SECRET_ACCESS_KEY
    
    # Configure signature version if specified in settings
    config_kwargs = {}
    if hasattr(settings, 'AWS_S3_SIGNATURE_VERSION') and settings.AWS_S3_SIGNATURE_VERSION:
        config_kwargs['signature_version'] = settings.AWS_S3_SIGNATURE_VERSION
    
    if config_kwargs:
        client_kwargs['config'] = Config(**config_kwargs)
    
    return boto3.client('s3', **client_kwargs)

def generate_presigned_url(s3_path, expiration=None, file_name=None, content_disposition=None):
    """
    Generate a pre-signed URL for an S3 object
    
    Args:
        s3_path: The full S3 URL or path of the object
        expiration: URL expiration time in seconds (defaults to S3_PRESIGNED_URL_EXPIRATION from settings)
        file_name: Optional filename to use for Content-Disposition
        content_disposition: Optional content disposition type ('inline' or 'attachment')
    
    Returns:
        tuple: (bool, str) - (Success status, Pre-signed URL or error message)
    """
    if expiration is None:
        expiration = getattr(settings, 'S3_PRESIGNED_URL_EXPIRATION', 3600)  # Default 1 hour
    try:
        # Extract the object key from the full S3 URL
        if s3_path.startswith('http'):
            bucket_name = settings.AWS_STORAGE_BUCKET_NAME
            object_key = s3_path.split(f"{bucket_name}.s3.{settings.AWS_S3_REGION_NAME}.amazonaws.com/")[1]
        else:
            object_key = s3_path

        s3_client = get_s3_client()
        
        # Set up parameters for the pre-signed URL
        params = {
            'Bucket': settings.AWS_STORAGE_BUCKET_NAME,
            'Key': object_key
        }
        
        # Add Content-Disposition header if filename is provided
        if file_name or content_disposition:
            response_headers = {}
            
            if content_disposition and file_name:
                # Both content disposition type and filename provided
                # URL encode the filename, preserving special characters
                encoded_filename = quote(file_name)
                response_headers['ContentDisposition'] = f'{content_disposition}; filename="{encoded_filename}"'
            elif content_disposition:
                # Only content disposition type provided
                response_headers['ContentDisposition'] = content_disposition
            elif file_name:
                # Only filename provided, default to inline
                # URL encode the filename, preserving special characters
                encoded_filename = quote(file_name)
                response_headers['ContentDisposition'] = f'inline; filename="{encoded_filename}"'
                
            params['ResponseContentDisposition'] = response_headers.get('ContentDisposition')
        
        # Generate the pre-signed URL
        url = s3_client.generate_presigned_url(
            'get_object',
            Params=params,
            ExpiresIn=expiration
        )
        
        return True, url
        
    except Exception as e:
        logger.error(f"Error generating pre-signed URL: {str(e)}")
        return False, str(e)

def generate_presigned_upload_url(object_key, content_type, expiration=None):
    """
    Generate a pre-signed URL for uploading a file to S3 (PUT).
    
    Args:
        object_key: S3 object key
        content_type: MIME type of the file
        expiration: URL expiration time in seconds (defaults to S3_PRESIGNED_URL_EXPIRATION from settings)
    """
    if expiration is None:
        expiration = getattr(settings, 'S3_PRESIGNED_URL_EXPIRATION', 3600)  # Default 1 hour
    """
    Generate a pre-signed URL for uploading a file to S3 (PUT).
    Args:
        object_key: The S3 object key (path/filename in the bucket)
        content_type: The MIME type of the file being uploaded
        expiration: URL expiration time in seconds (default 1 hour)
    Returns:
        tuple: (bool, str) - (Success status, Pre-signed URL or error message)
    """
    try:
        s3_client = get_s3_client()
        params = {
            'Bucket': settings.AWS_STORAGE_BUCKET_NAME,
            'Key': object_key,
            'ContentType': content_type,
            'ServerSideEncryption': settings.AWS_S3_SERVER_SIDE_ENCRYPTION,
        }
        # Only include SSEKMSKeyId if using KMS encryption and key is configured
        if settings.AWS_S3_SERVER_SIDE_ENCRYPTION == 'aws:kms' and settings.AWS_CMK_KEY_ID:
            params['SSEKMSKeyId'] = settings.AWS_CMK_KEY_ID
        
        url = s3_client.generate_presigned_url(
            'put_object',
            Params=params,
            ExpiresIn=expiration
        )
        
        # Ensure the URL includes the region
        if not settings.AWS_S3_REGION_NAME in url:
            url = url.replace(
                f"{settings.AWS_STORAGE_BUCKET_NAME}.s3.amazonaws.com",
                f"{settings.AWS_STORAGE_BUCKET_NAME}.s3.{settings.AWS_S3_REGION_NAME}.amazonaws.com"
            )
        
        return True, url
    except Exception as e:
        logger.error(f"Error generating pre-signed upload URL: {str(e)}")
        return False, str(e)

def upload_file_to_s3(file, profile_type, business_profile_id, document_type):
    """
    Upload a file to S3 with proper folder structure based on profile type
    
    Args:
        file: File object to upload
        profile_type: Type of profile (investor/startup)
        business_profile_id: UUID of the business profile
        document_type: Type of document being uploaded (e.g., 'id_proof', 'address_proof')
    
    Returns:
        tuple: (bool, str) - (Success status, S3 URL or error message)
    """
    try:
        client_kwargs = {'region_name': settings.AWS_S3_REGION_NAME}
        if settings.AWS_ACCESS_KEY_ID and settings.AWS_SECRET_ACCESS_KEY:
            client_kwargs['aws_access_key_id'] = settings.AWS_ACCESS_KEY_ID
            client_kwargs['aws_secret_access_key'] = settings.AWS_SECRET_ACCESS_KEY
        
        # Configure signature version if specified in settings
        config_kwargs = {}
        if hasattr(settings, 'AWS_S3_SIGNATURE_VERSION') and settings.AWS_S3_SIGNATURE_VERSION:
            config_kwargs['signature_version'] = settings.AWS_S3_SIGNATURE_VERSION
        
        if config_kwargs:
            client_kwargs['config'] = Config(**config_kwargs)
        
        s3_client = boto3.client('s3', **client_kwargs)
        
        # Generate unique filename
        file_extension = os.path.splitext(file.name)[1]
        unique_filename = f"{document_type}-{uuid.uuid4()}{file_extension}"
        
        # Create folder structure: profile_type-uuid/onboarding/document_type/filename
        folder_path = f"{profile_type}-{business_profile_id}/onboarding"
        s3_path = f"{folder_path}/{unique_filename}"
        
        # Upload file with encryption
        # Try KMS encryption first if configured, fallback to AES256 on permission errors
        extra_args = {
            'ContentType': file.content_type,
            'ServerSideEncryption': settings.AWS_S3_SERVER_SIDE_ENCRYPTION,
        }
        # Only include SSEKMSKeyId if using KMS encryption and key is configured
        if settings.AWS_S3_SERVER_SIDE_ENCRYPTION == 'aws:kms' and settings.AWS_CMK_KEY_ID:
            extra_args['SSEKMSKeyId'] = settings.AWS_CMK_KEY_ID
        
        try:
            s3_client.upload_fileobj(
                file,
                settings.AWS_STORAGE_BUCKET_NAME,
                s3_path,
                ExtraArgs=extra_args
            )
        except ClientError as kms_error:
            # If KMS encryption fails due to permission issues, retry with AES256
            error_code = kms_error.response.get('Error', {}).get('Code', '')
            if (settings.AWS_S3_SERVER_SIDE_ENCRYPTION == 'aws:kms' and 
                error_code == 'AccessDenied' and 
                'kms:GenerateDataKey' in str(kms_error)):
                logger.warning(f"KMS encryption failed due to permissions, falling back to AES256: {str(kms_error)}")
                # Reset file pointer for retry
                file.seek(0)
                # Retry with AES256 encryption
                extra_args_fallback = {
                    'ContentType': file.content_type,
                    'ServerSideEncryption': 'AES256',
                }
                s3_client.upload_fileobj(
                    file,
                    settings.AWS_STORAGE_BUCKET_NAME,
                    s3_path,
                    ExtraArgs=extra_args_fallback
                )
            else:
                raise  # Re-raise if it's not a KMS permission error
        
        # Generate URL
        url = f"https://{settings.AWS_STORAGE_BUCKET_NAME}.s3.{settings.AWS_S3_REGION_NAME}.amazonaws.com/{s3_path}"
        return True, url
        
    except ClientError as e:
        logger.error(f"Error uploading file to S3: {str(e)}")
        return False, str(e)
    except Exception as e:
        logger.error(f"Unexpected error uploading file to S3: {str(e)}")
        return False, "An unexpected error occurred while uploading the file"

def upload_dataroom_file_to_s3(file, profile_type, business_profile_id, dataroom_id, document_path):
    """
    Upload a file to S3 with proper folder structure for dataroom
    
    Args:
        file: File object to upload
        profile_type: Type of profile (investor/startup)
        business_profile_id: UUID of the business profile
        dataroom_id: UUID of the dataroom
        document_path: Path of the document within the dataroom
    
    Returns:
        tuple: (bool, str) - (Success status, S3 URL or error message)
    """
    try:
        client_kwargs = {'region_name': settings.AWS_S3_REGION_NAME}
        if settings.AWS_ACCESS_KEY_ID and settings.AWS_SECRET_ACCESS_KEY:
            client_kwargs['aws_access_key_id'] = settings.AWS_ACCESS_KEY_ID
            client_kwargs['aws_secret_access_key'] = settings.AWS_SECRET_ACCESS_KEY
        
        # Configure signature version if specified in settings
        config_kwargs = {}
        if hasattr(settings, 'AWS_S3_SIGNATURE_VERSION') and settings.AWS_S3_SIGNATURE_VERSION:
            config_kwargs['signature_version'] = settings.AWS_S3_SIGNATURE_VERSION
        
        if config_kwargs:
            client_kwargs['config'] = Config(**config_kwargs)
        
        s3_client = boto3.client('s3', **client_kwargs)
        
        # Generate unique filename while preserving original extension
        file_extension = os.path.splitext(file.name)[1]
        unique_filename = f"{uuid.uuid4()}{file_extension}"
        
        # Create folder structure: profile_type-uuid/dataroom-uuid/document_path/filename
        base_path = f"{profile_type}-{business_profile_id}/dataroom-{dataroom_id}"
        
        # Clean up document path (remove leading/trailing slashes and handle root path)
        clean_doc_path = document_path.strip('/')
        if clean_doc_path and clean_doc_path != '/':
            s3_path = f"{base_path}/{clean_doc_path}/{unique_filename}"
        else:
            s3_path = f"{base_path}/{unique_filename}"
        
        # Upload file with encryption
        # Try KMS encryption first if configured, fallback to AES256 on permission errors
        extra_args = {
            'ContentType': file.content_type,
            'ServerSideEncryption': settings.AWS_S3_SERVER_SIDE_ENCRYPTION,
        }
        # Only include SSEKMSKeyId if using KMS encryption and key is configured
        if settings.AWS_S3_SERVER_SIDE_ENCRYPTION == 'aws:kms' and settings.AWS_CMK_KEY_ID:
            extra_args['SSEKMSKeyId'] = settings.AWS_CMK_KEY_ID
        
        try:
            s3_client.upload_fileobj(
                file,
                settings.AWS_STORAGE_BUCKET_NAME,
                s3_path,
                ExtraArgs=extra_args
            )
        except ClientError as kms_error:
            # If KMS encryption fails due to permission issues, retry with AES256
            error_code = kms_error.response.get('Error', {}).get('Code', '')
            if (settings.AWS_S3_SERVER_SIDE_ENCRYPTION == 'aws:kms' and 
                error_code == 'AccessDenied' and 
                'kms:GenerateDataKey' in str(kms_error)):
                logger.warning(f"KMS encryption failed due to permissions, falling back to AES256: {str(kms_error)}")
                # Reset file pointer for retry
                file.seek(0)
                # Retry with AES256 encryption
                extra_args_fallback = {
                    'ContentType': file.content_type,
                    'ServerSideEncryption': 'AES256',
                }
                s3_client.upload_fileobj(
                    file,
                    settings.AWS_STORAGE_BUCKET_NAME,
                    s3_path,
                    ExtraArgs=extra_args_fallback
                )
            else:
                raise  # Re-raise if it's not a KMS permission error
        
        # Generate URL
        url = f"https://{settings.AWS_STORAGE_BUCKET_NAME}.s3.{settings.AWS_S3_REGION_NAME}.amazonaws.com/{s3_path}"
        return True, url
        
    except ClientError as e:
        logger.error(f"Error uploading file to S3: {str(e)}")
        return False, str(e)
    except Exception as e:
        logger.error(f"Unexpected error uploading file to S3: {str(e)}")
        return False, "An unexpected error occurred while uploading the file"

def get_presigned_document_url(url):
    """
    Generate a presigned URL for a document with appropriate content type
    
    Args:
        url: The S3 URL of the document
        
    Returns:
        str: Presigned URL for the document
    """
    try:
        file_extension = os.path.splitext(url)[1].lower()
        content_type = 'application/octet-stream'  # Default
        
        # Map common extensions to content types
        content_type_map = {
            '.pdf': 'application/pdf',
            '.doc': 'application/msword',
            '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            '.xls': 'application/vnd.ms-excel',
            '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.png': 'image/png',
            '.gif': 'image/gif',
            '.txt': 'text/plain'
        }
        
        if file_extension in content_type_map:
            content_type = content_type_map[file_extension]
        
        # Extract the object key from the full S3 URL
        if url.startswith('http'):
            bucket_name = settings.AWS_STORAGE_BUCKET_NAME
            region_part = f"{settings.AWS_S3_REGION_NAME}.amazonaws.com/"
            
            # Handle different S3 URL formats
            if f"{bucket_name}.s3.{region_part}" in url:
                object_key = url.split(f"{bucket_name}.s3.{region_part}")[1]
            elif f"s3.{region_part}{bucket_name}/" in url:
                object_key = url.split(f"s3.{region_part}{bucket_name}/")[1]
            else:
                logger.warning(f"[get_presigned_document_url] Could not parse object key from url: {url}")
                return url
        else:
            object_key = url
        s3_client = get_s3_client()
        filename = os.path.basename(object_key)
        url = s3_client.generate_presigned_url(
            'get_object',
            Params={
                'Bucket': settings.AWS_STORAGE_BUCKET_NAME,
                'Key': object_key,
                'ResponseContentType': content_type,
                'ResponseContentDisposition': f'attachment; filename="{filename}"'
            },
            ExpiresIn=getattr(settings, 'S3_PRESIGNED_URL_EXPIRATION', 3600)  # Default 1 hour
        )
        return url
        
    except Exception as e:
        logger.error(f"Error generating pre-signed document URL: {str(e)}")
        return url  # Return original URL on error


def parse_s3_url(s3_url: str):
    """
    Parse an S3 URL of the form https://<bucket>.s3.<region>.amazonaws.com/<key>
    into (bucket, key). Returns (None, None) if parsing fails.
    """
    try:
        if not s3_url.startswith('http'):
            # Treat as key only in current bucket
            return settings.AWS_STORAGE_BUCKET_NAME, s3_url

        # Expected formats:
        # - https://{bucket}.s3.{region}.amazonaws.com/{key}
        # - https://s3.{region}.amazonaws.com/{bucket}/{key}
        region_part = f"{settings.AWS_S3_REGION_NAME}.amazonaws.com/"
        if f".s3.{region_part}" in s3_url:
            # Virtual-hosted style
            bucket = s3_url.split('https://')[1].split('.s3.')[0]
            key = s3_url.split(f".s3.{region_part}")[1]
            return bucket, key
        if f"s3.{region_part}" in s3_url:
            # Path-style
            rest = s3_url.split(f"s3.{region_part}")[1]
            bucket, key = rest.split('/', 1)
            return bucket, key
        logger.warning(f"[parse_s3_url] Could not parse S3 URL: {s3_url}")
        return None, None
    except Exception as e:
        logger.error(f"[parse_s3_url] Error parsing S3 URL: {str(e)}")
        return None, None


def copy_to_bucket_from_url(source_url: str, destination_bucket: str, destination_key: str) -> bool:
    """
    Copy an object referenced by a URL (in the primary bucket) to a destination bucket/key.
    Returns True on success, False on failure.
    """
    try:
        source_bucket, source_key = parse_s3_url(source_url)
        if not source_bucket or not source_key:
            return False
        s3_client = get_s3_client()
        copy_source = {'Bucket': source_bucket, 'Key': source_key}
        s3_client.copy(copy_source, destination_bucket, destination_key)
        logger.debug(f"Copied S3 object from {source_bucket}/{source_key} to {destination_bucket}/{destination_key}")
        return True
    except Exception as e:
        logger.error(f"Error copying object to bucket: {str(e)}")
        return False


def slugify_name(name: str) -> str:
    """Create a simple slug from a company or folder name."""
    try:
        value = name.strip().lower()
        # Replace non-alphanumeric with hyphens, collapse repeats
        import re
        value = re.sub(r'[^a-z0-9]+', '-', value)
        value = re.sub(r'-{2,}', '-', value).strip('-')
        return value or 'tenant'
    except Exception:
        return 'tenant'


def build_rag_key(company_name: str, dataroom_id: str, document_path: str, filename: str, version_number: int) -> str:
    """
    Build the destination key for RAG ingestion bucket using the required path structure.
    Example: acme-corp/dataroom-<uuid>/path/to/contract-v1.pdf
    """
    tenant_slug = slugify_name(company_name)
    relative_path = (document_path or '/').lstrip('/')
    base, ext = os.path.splitext(filename)
    versioned_name = f"{base}-v{version_number}{ext}"
    if relative_path and relative_path != '/':
        return f"{tenant_slug}/dataroom-{dataroom_id}/{relative_path}/{versioned_name}"
    return f"{tenant_slug}/dataroom-{dataroom_id}/{versioned_name}"


def upload_watermarked_pdf_to_s3(pdf_content, document_id, user_id, version_number=None):
    """
    Upload watermarked PDF to temporary S3 bucket.
    
    Args:
        pdf_content: Binary content of the watermarked PDF
        document_id: UUID of the document
        user_id: ID of the user
        version_number: Optional version number of the document (for version-specific caching)
        
    Returns:
        tuple: (bool, str) - (Success status, S3 object key or error message)
    """
    try:
        s3_client = get_s3_client()
        if version_number is not None:
            object_key = f"watermarked_pdf_{document_id}_{user_id}_v{version_number}.pdf"
        else:
            object_key = f"watermarked_pdf_{document_id}_{user_id}.pdf"
        
        # Upload to temp bucket
        extra_args = {
            'ContentType': 'application/pdf',
            'ServerSideEncryption': settings.AWS_S3_SERVER_SIDE_ENCRYPTION,
        }
        
        # Only add KMS key ID if it's configured
        if hasattr(settings, 'AWS_CMK_KEY_ID') and settings.AWS_CMK_KEY_ID:
            extra_args['SSEKMSKeyId'] = settings.AWS_CMK_KEY_ID
        
        s3_client.put_object(
            Bucket=settings.AWS_TEMP_STORAGE_BUCKET_NAME,
            Key=object_key,
            Body=pdf_content,
            **extra_args
        )
        
        logger.info(f"Successfully uploaded watermarked PDF to S3: {object_key}")
        return True, object_key
        
    except ClientError as e:
        logger.error(f"Error uploading watermarked PDF to S3: {str(e)}")
        return False, str(e)
    except Exception as e:
        logger.error(f"Unexpected error uploading watermarked PDF to S3: {str(e)}")
        return False, str(e)


def check_watermarked_pdf_exists_in_s3(document_id, user_id, version_number=None):
    """
    Check if watermarked PDF exists in S3 temp bucket.
    
    Args:
        document_id: UUID of the document
        user_id: ID of the user
        version_number: Optional version number of the document (for version-specific caching)
        
    Returns:
        tuple: (bool, str) - (Exists status, S3 object key or None)
    """
    try:
        s3_client = get_s3_client()
        if version_number is not None:
            object_key = f"watermarked_pdf_{document_id}_{user_id}_v{version_number}.pdf"
        else:
            object_key = f"watermarked_pdf_{document_id}_{user_id}.pdf"
        
        s3_client.head_object(
            Bucket=settings.AWS_TEMP_STORAGE_BUCKET_NAME,
            Key=object_key
        )
        
        logger.debug(f"Watermarked PDF exists in S3: {object_key}")
        return True, object_key
        
    except ClientError as e:
        error_code = e.response.get('Error', {}).get('Code', '')
        if error_code == '404':
            logger.debug(f"Watermarked PDF not found in S3: {object_key}")
            return False, None
        else:
            logger.error(f"Error checking watermarked PDF in S3: {str(e)}")
            return False, None
    except Exception as e:
        logger.error(f"Unexpected error checking watermarked PDF in S3: {str(e)}")
        return False, None


def get_watermarked_pdf_presigned_url(document_id, user_id, version_number=None, expiration=None):
    """
    Generate presigned URL for watermarked PDF from S3 temp bucket.
    
    Args:
        document_id: UUID of the document
        user_id: ID of the user
        version_number: Optional version number of the document (for version-specific caching)
        expiration: URL expiration time in seconds (defaults to S3_PRESIGNED_URL_EXPIRATION from settings)
        
    Returns:
        tuple: (bool, str) - (Success status, Presigned URL or error message)
    """
    if expiration is None:
        expiration = getattr(settings, 'S3_PRESIGNED_URL_EXPIRATION', 3600)  # Default 1 hour
    
    try:
        s3_client = get_s3_client()
        if version_number is not None:
            object_key = f"watermarked_pdf_{document_id}_{user_id}_v{version_number}.pdf"
        else:
            object_key = f"watermarked_pdf_{document_id}_{user_id}.pdf"
        
        url = s3_client.generate_presigned_url(
            'get_object',
            Params={
                'Bucket': settings.AWS_TEMP_STORAGE_BUCKET_NAME,
                'Key': object_key,
                'ResponseContentType': 'application/pdf',
                'ResponseContentDisposition': 'inline'
            },
            ExpiresIn=expiration
        )
        
        logger.debug(f"Generated presigned URL for watermarked PDF: {object_key}")
        return True, url
        
    except Exception as e:
        logger.error(f"Error generating presigned URL for watermarked PDF: {str(e)}")
        return False, str(e)


def get_watermarked_pdf_content_from_s3(document_id, user_id, version_number=None):
    """
    Download watermarked PDF content from S3 temp bucket.
    
    Args:
        document_id: UUID of the document
        user_id: ID of the user
        version_number: Optional version number of the document (for version-specific caching)
        
    Returns:
        tuple: (bool, bytes or str) - (Success status, PDF content or error message)
    """
    try:
        s3_client = get_s3_client()
        if version_number is not None:
            object_key = f"watermarked_pdf_{document_id}_{user_id}_v{version_number}.pdf"
        else:
            object_key = f"watermarked_pdf_{document_id}_{user_id}.pdf"
        
        response = s3_client.get_object(
            Bucket=settings.AWS_TEMP_STORAGE_BUCKET_NAME,
            Key=object_key
        )
        
        pdf_content = response['Body'].read()
        
        if len(pdf_content) == 0:
            logger.warning(f"Watermarked PDF from S3 is empty for document {document_id}")
            return False, "PDF content is empty"
        
        logger.info(f"Successfully downloaded watermarked PDF from S3: {object_key} ({len(pdf_content)} bytes)")
        return True, pdf_content
        
    except ClientError as e:
        error_code = e.response.get('Error', {}).get('Code', '')
        if error_code == 'NoSuchKey':
            logger.debug(f"Watermarked PDF not found in S3: {object_key}")
            return False, "PDF not found in S3"
        else:
            logger.error(f"Error downloading watermarked PDF from S3: {str(e)}")
            return False, str(e)
    except Exception as e:
        logger.error(f"Unexpected error downloading watermarked PDF from S3: {str(e)}")
        return False, str(e)


def upload_watermarked_image_to_s3(image_content, document_id, user_id, image_format='jpg', version_number=None):
    """
    Upload watermarked image to temporary S3 bucket.
    
    Args:
        image_content: Binary content of the watermarked image
        document_id: UUID of the document
        user_id: ID of the user
        image_format: Format of the image ('jpg', 'png', 'jpeg', etc.) - defaults to 'jpg'
        version_number: Optional version number of the document (for version-specific caching)
        
    Returns:
        tuple: (bool, str) - (Success status, S3 object key or error message)
    """
    try:
        s3_client = get_s3_client()
        # Normalize image format (jpeg -> jpg)
        if image_format.lower() == 'jpeg':
            image_format = 'jpg'
        if version_number is not None:
            object_key = f"watermarked_image_{document_id}_{user_id}_v{version_number}.{image_format.lower()}"
        else:
            object_key = f"watermarked_image_{document_id}_{user_id}.{image_format.lower()}"
        
        # Determine content type based on format
        content_type_map = {
            'jpg': 'image/jpeg',
            'jpeg': 'image/jpeg',
            'png': 'image/png',
            'gif': 'image/gif',
            'webp': 'image/webp'
        }
        content_type = content_type_map.get(image_format.lower(), 'image/jpeg')
        
        # Upload to temp bucket
        extra_args = {
            'ContentType': content_type,
            'ServerSideEncryption': settings.AWS_S3_SERVER_SIDE_ENCRYPTION,
        }
        
        # Only add KMS key ID if it's configured
        if hasattr(settings, 'AWS_CMK_KEY_ID') and settings.AWS_CMK_KEY_ID:
            extra_args['SSEKMSKeyId'] = settings.AWS_CMK_KEY_ID
        
        s3_client.put_object(
            Bucket=settings.AWS_TEMP_STORAGE_BUCKET_NAME,
            Key=object_key,
            Body=image_content,
            **extra_args
        )
        
        logger.info(f"Successfully uploaded watermarked image to S3: {object_key}")
        return True, object_key
        
    except ClientError as e:
        logger.error(f"Error uploading watermarked image to S3: {str(e)}")
        return False, str(e)
    except Exception as e:
        logger.error(f"Unexpected error uploading watermarked image to S3: {str(e)}")
        return False, str(e)


def check_watermarked_image_exists_in_s3(document_id, user_id, image_format='jpg', version_number=None):
    """
    Check if watermarked image exists in S3 temp bucket.
    
    Args:
        document_id: UUID of the document
        user_id: ID of the user
        image_format: Format of the image ('jpg', 'png', 'jpeg', etc.) - defaults to 'jpg'
        version_number: Optional version number of the document (for version-specific caching)
        
    Returns:
        tuple: (bool, str) - (Exists status, S3 object key or None)
    """
    try:
        s3_client = get_s3_client()
        # Normalize image format (jpeg -> jpg)
        if image_format.lower() == 'jpeg':
            image_format = 'jpg'
        if version_number is not None:
            object_key = f"watermarked_image_{document_id}_{user_id}_v{version_number}.{image_format.lower()}"
        else:
            object_key = f"watermarked_image_{document_id}_{user_id}.{image_format.lower()}"
        
        s3_client.head_object(
            Bucket=settings.AWS_TEMP_STORAGE_BUCKET_NAME,
            Key=object_key
        )
        
        logger.debug(f"Watermarked image exists in S3: {object_key}")
        return True, object_key
        
    except ClientError as e:
        error_code = e.response.get('Error', {}).get('Code', '')
        if error_code == '404':
            logger.debug(f"Watermarked image not found in S3: {object_key}")
            return False, None
        else:
            logger.error(f"Error checking watermarked image in S3: {str(e)}")
            return False, None
    except Exception as e:
        logger.error(f"Unexpected error checking watermarked image in S3: {str(e)}")
        return False, None


def get_watermarked_image_presigned_url(document_id, user_id, image_format='jpg', version_number=None, expiration=None):
    """
    Generate presigned URL for watermarked image from S3 temp bucket.
    
    Args:
        document_id: UUID of the document
        user_id: ID of the user
        image_format: Format of the image ('jpg', 'png', 'jpeg', etc.) - defaults to 'jpg'
        version_number: Optional version number of the document (for version-specific caching)
        expiration: URL expiration time in seconds (defaults to S3_PRESIGNED_URL_EXPIRATION from settings)
        
    Returns:
        tuple: (bool, str) - (Success status, Presigned URL or error message)
    """
    if expiration is None:
        expiration = getattr(settings, 'S3_PRESIGNED_URL_EXPIRATION', 3600)  # Default 1 hour
    
    try:
        s3_client = get_s3_client()
        # Normalize image format (jpeg -> jpg)
        if image_format.lower() == 'jpeg':
            image_format = 'jpg'
        if version_number is not None:
            object_key = f"watermarked_image_{document_id}_{user_id}_v{version_number}.{image_format.lower()}"
        else:
            object_key = f"watermarked_image_{document_id}_{user_id}.{image_format.lower()}"
        
        # Determine content type based on format
        content_type_map = {
            'jpg': 'image/jpeg',
            'jpeg': 'image/jpeg',
            'png': 'image/png',
            'gif': 'image/gif',
            'webp': 'image/webp'
        }
        content_type = content_type_map.get(image_format.lower(), 'image/jpeg')
        
        url = s3_client.generate_presigned_url(
            'get_object',
            Params={
                'Bucket': settings.AWS_TEMP_STORAGE_BUCKET_NAME,
                'Key': object_key,
                'ResponseContentType': content_type,
                'ResponseContentDisposition': 'inline'
            },
            ExpiresIn=expiration
        )
        
        logger.debug(f"Generated presigned URL for watermarked image: {object_key}")
        return True, url
        
    except Exception as e:
        logger.error(f"Error generating presigned URL for watermarked image: {str(e)}")
        return False, str(e)


def get_watermarked_image_content_from_s3(document_id, user_id, image_format='jpg', version_number=None):
    """
    Download watermarked image content from S3 temp bucket.
    
    Args:
        document_id: UUID of the document
        user_id: ID of the user
        image_format: Format of the image ('jpg', 'png', 'jpeg', etc.) - defaults to 'jpg'
        version_number: Optional version number of the document (for version-specific caching)
        
    Returns:
        tuple: (bool, bytes or str) - (Success status, Image content or error message)
    """
    try:
        s3_client = get_s3_client()
        # Normalize image format (jpeg -> jpg)
        if image_format.lower() == 'jpeg':
            image_format = 'jpg'
        if version_number is not None:
            object_key = f"watermarked_image_{document_id}_{user_id}_v{version_number}.{image_format.lower()}"
        else:
            object_key = f"watermarked_image_{document_id}_{user_id}.{image_format.lower()}"
        
        response = s3_client.get_object(
            Bucket=settings.AWS_TEMP_STORAGE_BUCKET_NAME,
            Key=object_key
        )
        
        image_content = response['Body'].read()
        
        if len(image_content) == 0:
            logger.warning(f"Watermarked image from S3 is empty for document {document_id}")
            return False, "Image content is empty"
        
        logger.info(f"Successfully downloaded watermarked image from S3: {object_key} ({len(image_content)} bytes)")
        return True, image_content
        
    except ClientError as e:
        error_code = e.response.get('Error', {}).get('Code', '')
        if error_code == 'NoSuchKey':
            logger.debug(f"Watermarked image not found in S3: {object_key}")
            return False, "Image not found in S3"
        else:
            logger.error(f"Error downloading watermarked image from S3: {str(e)}")
            return False, str(e)
    except Exception as e:
        logger.error(f"Unexpected error downloading watermarked image from S3: {str(e)}")
        return False, str(e)
