from django.core.validators import FileExtensionValidator
from django.core.exceptions import ValidationError
from .validators import validate_file_size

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