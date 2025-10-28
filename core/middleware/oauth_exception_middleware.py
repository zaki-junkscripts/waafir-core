"""
Middleware to handle OAuth exceptions gracefully.
"""
from django.shortcuts import redirect
from django.contrib import messages
from social_core.exceptions import (
    AuthException, 
    AuthCanceled, 
    AuthForbidden, 
    AuthTokenError,
    AuthUnknownError,
    AuthStateForbidden,
    AuthStateMissing
)
from requests.exceptions import ConnectionError, Timeout, RequestException
import logging

logger = logging.getLogger(__name__)


class OAuthExceptionMiddleware:
    """
    Middleware to catch and handle OAuth-related exceptions.
    
    This catches exceptions that occur during the OAuth flow and
    converts them into user-friendly error messages.
    """
    
    def __init__(self, get_response):
        self.get_response = get_response
    
    def __call__(self, request):
        return self.get_response(request)
    
    def process_exception(self, request, exception):
        """
        Process exceptions that occur during OAuth authentication.
        """
        # Only handle OAuth-related paths
        if not request.path.startswith('/oauth/'):
            return None
        
        # Handle social auth exceptions
        if isinstance(exception, AuthCanceled):
            logger.warning(f"OAuth cancelled by user: {str(exception)}")
            messages.warning(request, 'Google authentication was cancelled. Please try again or use email/password login.')
            return redirect('login')
        
        elif isinstance(exception, AuthForbidden):
            logger.warning(f"OAuth forbidden: {str(exception)}")
            messages.error(request, 'Access to your Google account was denied. Please check your permissions.')
            return redirect('login')
        
        elif isinstance(exception, (AuthStateForbidden, AuthStateMissing)):
            logger.error(f"OAuth state error: {str(exception)}")
            messages.error(request, 'Authentication session expired. Please try logging in again.')
            return redirect('login')
        
        elif isinstance(exception, AuthTokenError):
            logger.error(f"OAuth token error: {str(exception)}")
            messages.error(request, 'Authentication token error. Please try logging in again.')
            return redirect('login')
        
        elif isinstance(exception, AuthUnknownError):
            logger.error(f"OAuth unknown error: {str(exception)}")
            messages.error(request, 'An unknown authentication error occurred. Please try again.')
            return redirect('login')
        
        elif isinstance(exception, AuthException):
            logger.error(f"OAuth general exception: {str(exception)}")
            messages.error(request, 'Google authentication failed. Please try again or use email/password login.')
            return redirect('login')
        
        # Handle connection errors
        elif isinstance(exception, ConnectionError):
            logger.error(f"OAuth connection error: {str(exception)}")
            messages.error(request, 'Unable to connect to Google. Please check your internet connection and try again.')
            return redirect('login')
        
        elif isinstance(exception, Timeout):
            logger.error(f"OAuth timeout error: {str(exception)}")
            messages.error(request, 'Google authentication timed out. Please try again.')
            return redirect('login')
        
        elif isinstance(exception, RequestException):
            logger.error(f"OAuth request error: {str(exception)}")
            messages.error(request, 'Network error during authentication. Please check your connection and try again.')
            return redirect('login')
        
        # Return None to let Django handle other exceptions normally
        return None

