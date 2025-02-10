from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from .messages import ErrorMessages

def handle_exception(request, exception, default_message=None):
    """
    Generic exception handler that logs errors and sets appropriate messages
    
    Args:
        request: The HTTP request object
        exception: The caught exception
        default_message: Optional default message to show if no specific handler exists
    """
    if isinstance(exception, ValidationError):
        messages.error(request, str(exception))
    elif isinstance(exception, IntegrityError):
        messages.error(request, ErrorMessages.INTEGRITY_ERROR)
    else:
        # Log the actual error here (you may want to add proper logging)
        print(f"Unexpected error: {str(exception)}")
        messages.error(request, default_message or str(exception)) 