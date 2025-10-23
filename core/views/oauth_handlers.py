"""
Custom OAuth error handlers for social authentication.
"""
from django.shortcuts import redirect, render
from django.contrib import messages
from social_core.exceptions import AuthException, AuthCanceled, AuthForbidden, AuthTokenError
import logging

logger = logging.getLogger(__name__)


def oauth_error_handler(request):
    """
    Handle OAuth authentication errors gracefully.
    
    This view is called when OAuth authentication fails.
    It provides user-friendly error messages and redirects to login.
    
    The error details are passed as GET parameters by social-auth-app-django.
    """
    # Get error information from request
    error = request.GET.get('error', '')
    error_description = request.GET.get('error_description', '')
    
    # Log the error for debugging
    logger.error(f"OAuth authentication error: {error} - {error_description}")
    
    # Determine the type of error and provide appropriate message
    if 'cancel' in error.lower() or 'denied' in error.lower():
        messages.warning(request, 'Google authentication was cancelled. Please try again or use email/password login.')
    elif 'forbidden' in error.lower() or 'access_denied' in error.lower():
        messages.error(request, 'Access to your Google account was denied. Please check your permissions.')
    elif 'token' in error.lower():
        messages.error(request, 'Authentication token error. Please try logging in again.')
    elif 'connection' in error.lower() or 'Connection' in error_description:
        messages.error(request, 'Unable to connect to Google. Please check your internet connection and try again.')
    elif 'timeout' in error.lower() or 'Timeout' in error_description:
        messages.error(request, 'Google authentication timed out. Please try again.')
    elif 'RemoteDisconnected' in error_description or 'aborted' in error_description:
        messages.error(request, 'Connection to Google was interrupted. Please check your internet connection and try again.')
    elif error or error_description:
        # Log specific error but show generic message
        logger.error(f"OAuth specific error - Error: {error}, Description: {error_description}")
        messages.error(request, 'Google authentication failed. Please try again or use email/password login.')
    else:
        # Generic error message when no specific error is provided
        messages.error(request, 'Google authentication encountered an issue. Please try again or use email/password login.')
    
    # Redirect back to login page
    return redirect('login')


def oauth_disconnect_handler(request, exception):
    """
    Handle OAuth disconnect errors.
    """
    logger.error(f"OAuth disconnect error: {str(exception)}", exc_info=True)
    messages.error(request, 'Failed to disconnect Google account. Please try again.')
    return redirect('user_profile_view')

