from django.core.validators import FileExtensionValidator
from django.core.exceptions import ValidationError
from .validators import validate_file_size
import magic
import base64
import binascii
import logging

logger = logging.getLogger(__name__)

class FileValidators:
    """File validation utilities for different document types"""

    # File type constants
    IMAGE_TYPES = ['jpg', 'jpeg', 'png']
    PDF_TYPE = ['pdf']
    DOCUMENT_TYPES = ['pdf', 'doc', 'docx', 'xls', 'xlsx']
    IMAGE_AND_PDF = ['pdf', 'jpg', 'jpeg', 'png']
    DATAROOM_TYPES = ['pdf', 'doc', 'docx', 'xls', 'xlsx', 'txt', 'csv', 'jpg', 'jpeg', 'png', 'ppt', 'pptx']

    # Field type mappings
    FIELD_TYPES = {
        'registration_certificate': IMAGE_AND_PDF,
        'group_structure_file': IMAGE_AND_PDF,
        'shareholder_file': DOCUMENT_TYPES,
        'shareholder_picture': IMAGE_TYPES,
        'shareholder_address_proof': IMAGE_AND_PDF,
        'document': DATAROOM_TYPES
    }

    # Friendly type descriptions
    TYPE_DESCRIPTIONS = {
        'registration_certificate': 'PDF, JPG, JPEG, or PNG',
        'group_structure_file': 'PDF, JPG, JPEG, or PNG',
        'shareholder_file': 'PDF, DOC, DOCX, XLS, or XLSX',
        'shareholder_pictures': 'Image files (JPG, JPEG, PNG)',
        'shareholder_address_proofs': 'PDF, JPG, JPEG, or PNG',
        'document': 'PDF, DOC, DOCX, XLS, XLSX, TXT, CSV, JPG, JPEG, PNG, PPT, or PPTX'
    }
    
    # MIME type mappings for content validation
    MIME_TYPE_MAP = {
        'pdf': ['application/pdf'],
        'jpg': ['image/jpeg'],
        'jpeg': ['image/jpeg'],
        'png': ['image/png'],
        'doc': ['application/msword', 'application/vnd.ms-word'],
        'docx': ['application/vnd.openxmlformats-officedocument.wordprocessingml.document'],
        'xls': ['application/vnd.ms-excel'],
        'xlsx': ['application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'],
    }
    
    # Allowed MIME types per field
    FIELD_MIME_TYPES = {
        'registration_certificate': ['application/pdf', 'image/jpeg', 'image/png'],
        'group_structure_file': ['application/pdf', 'image/jpeg', 'image/png'],
        'shareholder_file': [
            'application/pdf',
            'application/msword',
            'application/vnd.ms-word',
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            'application/vnd.ms-excel',
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        ],
        'shareholder_picture': ['image/jpeg', 'image/png'],
        'shareholder_address_proof': ['application/pdf', 'image/jpeg', 'image/png'],
    }

    @classmethod
    def validate_file(cls, file, field_name):
        """
        Generic file validator that handles all file types based on field name
        
        Args:
            file: The file to validate
            field_name: Name of the field (determines allowed file types)
            
        Raises:
            ValidationError: If file validation fails
        """
        allowed_extensions = cls.FIELD_TYPES.get(field_name, [])
        if not allowed_extensions:
            raise ValidationError(f"Unknown field type: {field_name}")

        validators = [
            FileExtensionValidator(allowed_extensions=allowed_extensions),
            validate_file_size
        ]

        for validator in validators:
            validator(file)

    @classmethod
    def get_validator_for_field(cls, field_name):
        """Get the appropriate validator function for a given field"""
        def validator(file):
            return cls.validate_file(file, field_name)
        return validator if field_name in cls.FIELD_TYPES else None

    @classmethod
    def get_friendly_error_message(cls, field_name, error_message):
        """Convert technical file validation errors to user-friendly messages"""
        if "File extension" in error_message:
            return f"Please upload a {cls.TYPE_DESCRIPTIONS.get(field_name, 'valid')} file"
        elif "30MB" in error_message:
            return "File size must not exceed 30MB"
        return error_message

    @classmethod
    def get_allowed_extensions(cls, field_name):
        """Get allowed file extensions for a field"""
        return cls.FIELD_TYPES.get(field_name, [])
    
    @classmethod
    def validate_file_content(cls, file_content_bytes, field_name, file_extension):
        """
        Validate file content using magic bytes to detect actual file type.
        This prevents malicious files renamed with valid extensions.
        
        Args:
            file_content_bytes: First bytes of the file (at least 1024 bytes recommended)
            field_name: Name of the field (determines allowed file types)
            file_extension: Expected file extension (e.g., '.pdf', '.jpg')
            
        Raises:
            ValidationError: If file content doesn't match expected type
        """
        if not file_content_bytes or len(file_content_bytes) < 4:
            raise ValidationError('File content is too small to validate. Please upload a valid file.')
        
        try:
            # Detect actual MIME type from file content (magic bytes)
            mime = magic.Magic(mime=True)
            detected_mime = mime.from_buffer(file_content_bytes)
            
            # Get allowed MIME types for this field
            allowed_mime_types = cls.FIELD_MIME_TYPES.get(field_name, [])
            
            if not allowed_mime_types:
                logger.warning(f"No MIME type validation defined for field: {field_name}")
                return  # Skip validation if no rules defined
            
            # Normalize file extension (remove dot, lowercase)
            ext = file_extension.lstrip('.').lower()
            
            # Get expected MIME types for this extension
            expected_mime_types = cls.MIME_TYPE_MAP.get(ext, [])
            
            # Check if detected MIME type is in allowed list
            if detected_mime not in allowed_mime_types:
                raise ValidationError(
                    f'Invalid file content. File appears to be {detected_mime}, but only '
                    f'{cls.TYPE_DESCRIPTIONS.get(field_name, "allowed file types")} are allowed.'
                )
            
            # Additional check: ensure detected MIME matches expected extension
            if expected_mime_types and detected_mime not in expected_mime_types:
                raise ValidationError(
                    f'File extension ({file_extension}) does not match file content. '
                    f'File appears to be {detected_mime}. This may be a malicious file.'
                )
            
            logger.info(f"File content validated: {field_name}, extension: {file_extension}, MIME: {detected_mime}")
            
        except magic.MagicException as e:
            logger.error(f"Error detecting file type: {str(e)}")
            raise ValidationError('Unable to validate file content. Please ensure the file is not corrupted.')
        except Exception as e:
            logger.error(f"Unexpected error validating file content: {str(e)}")
            raise ValidationError('Error validating file content. Please try again.')
    
    @classmethod
    def validate_file_content_from_base64(cls, base64_content, field_name, file_extension):
        """
        Validate file content from base64 encoded string.
        Used when client sends file content for validation before upload.
        
        Args:
            base64_content: Base64 encoded file content (first bytes)
            field_name: Name of the field
            file_extension: Expected file extension
            
        Raises:
            ValidationError: If file content doesn't match expected type
        """
        try:
            # Decode base64 content
            file_bytes = base64.b64decode(base64_content)
            cls.validate_file_content(file_bytes, field_name, file_extension)
        except (binascii.Error, ValueError) as e:
            raise ValidationError('Invalid file content encoding.') 