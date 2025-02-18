import os
import uuid
from django.conf import settings
import boto3
from botocore.exceptions import ClientError
import logging

logger = logging.getLogger(__name__)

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
        s3_client = boto3.client(
            's3',
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            region_name=settings.AWS_S3_REGION_NAME
        )
        
        # Generate unique filename
        file_extension = os.path.splitext(file.name)[1]
        unique_filename = f"{document_type}-{uuid.uuid4()}{file_extension}"
        
        # Create folder structure: profile_type-uuid/onboarding/document_type/filename
        folder_path = f"{profile_type}-{business_profile_id}/onboarding"
        s3_path = f"{folder_path}/{unique_filename}"
        
        # Upload file
        s3_client.upload_fileobj(
            file,
            settings.AWS_STORAGE_BUCKET_NAME,
            s3_path,
            ExtraArgs={
                'ContentType': file.content_type
            }
        )
        
        # Generate URL
        url = f"https://{settings.AWS_STORAGE_BUCKET_NAME}.s3.{settings.AWS_S3_REGION_NAME}.amazonaws.com/{s3_path}"
        return True, url
        
    except ClientError as e:
        logger.error(f"Error uploading file to S3: {str(e)}")
        return False, str(e)
    except Exception as e:
        logger.error(f"Unexpected error uploading file to S3: {str(e)}")
        return False, "An unexpected error occurred while uploading the file" 