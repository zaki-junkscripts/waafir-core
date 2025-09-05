from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from .messages import ErrorMessages
import logging

logger = logging.getLogger(__name__)

def add_validation_errors_to_messages(request, validation_error):
    """
    Properly extracts and adds validation error messages to the messages framework
    
    Args:
        request: The HTTP request object
        validation_error: The ValidationError object to process
    """
    if hasattr(validation_error, 'error_dict'):
        # Form field errors (dictionary)
        for field, errors in validation_error.error_dict.items():
            for error in errors:
                for message in error.messages:
                    messages.error(request, message)
    elif hasattr(validation_error, 'error_list'):
        # Multiple errors (list)
        for error in validation_error.error_list:
            if hasattr(error, 'messages'):
                for message in error.messages:
                    messages.error(request, message)
            else:
                messages.error(request, str(error))
    elif hasattr(validation_error, 'message_list'):
        # Direct message list
        for message in validation_error.message_list:
            messages.error(request, message)
    elif hasattr(validation_error, 'messages'):
        # Simple message list
        for message in validation_error.messages:
            messages.error(request, message)
    else:
        # Fallback to single message (without brackets)
        error_message = str(validation_error)
        if error_message.startswith('[') and error_message.endswith(']'):
            error_message = error_message[1:-1]
        messages.error(request, error_message)

def handle_exception(request, exception, default_message=None):
    """
    Generic exception handler that logs errors and sets appropriate messages
    
    Args:
        request: The HTTP request object
        exception: The caught exception
        default_message: Optional default message to show if no specific handler exists
    """
    if isinstance(exception, ValidationError):
        add_validation_errors_to_messages(request, exception)
    elif isinstance(exception, IntegrityError):
        messages.error(request, ErrorMessages.INTEGRITY_ERROR)
    else:
        # Log the actual error
        logger.error(f"Unexpected error: {str(exception)}", exc_info=True)
        messages.error(request, default_message or str(exception)) 