from django.core.exceptions import ValidationError
from django.core.validators import EmailValidator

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


def validate_email_address(email):
    """
    Validates an email address using Django's EmailValidator.
    Args:
        email: The email string to validate
    Raises:
        ValidationError: If the email is not valid
    """
    validator = EmailValidator()
    validator(email)