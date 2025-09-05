from django.core.exceptions import ValidationError

def validate_file_size(value):
    """
    Validates that the file size is not greater than 30MB
    Args:
        value: The file field value to validate
    Raises:
        ValidationError: If the file size exceeds 30MB
    """
    filesize = value.size
    if filesize > 31457280:  # 30MB in bytes
        raise ValidationError("The maximum file size that can be uploaded is 30MB") 