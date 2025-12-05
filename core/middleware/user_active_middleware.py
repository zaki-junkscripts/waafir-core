from django.contrib.auth import logout
from django.shortcuts import redirect
from django.contrib import messages
from django.contrib.auth import get_user_model
import logging

logger = logging.getLogger(__name__)
User = get_user_model()


class UserActiveMiddleware:
    """
    Middleware to check if authenticated users are still active.
    If a user becomes inactive (e.g., admin deactivates them),
    they are logged out immediately on their next request.
    """
    
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Only check authenticated users
        if request.user.is_authenticated:
            # Paths that should bypass this check (to avoid redirect loops)
            exempt_paths = [
                '/logout/',
                '/login/',
                '/register/',
                '/static/',
                '/media/',
                '/admin/login/',
                '/password-reset/',
            ]
            
            # Don't check for exempt paths
            if not any(request.path.startswith(path) for path in exempt_paths):
                try:
                    # Fetch fresh user data from database to check current status
                    # This ensures we catch changes made by admin even if user is already logged in
                    user = User.objects.get(pk=request.user.pk)
                    
                    # If user is no longer active, logout immediately
                    if not user.is_active:
                        logger.warning(
                            f"User {user.email} (ID: {user.id}) attempted to access {request.path} "
                            f"but account is inactive. Logging out immediately."
                        )
                        
                        # Clear session data
                        request.session.flush()
                        
                        # Logout the user
                        logout(request)
                        
                        # Add error message
                        messages.error(
                            request,
                            'Your account has been deactivated. Please contact support if you believe this is an error.'
                        )
                        
                        # Handle AJAX requests differently
                        if request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.content_type == 'application/json':
                            from django.http import JsonResponse
                            return JsonResponse({
                                'error': 'Your account has been deactivated.',
                                'redirect': '/login/',
                                'logout': True
                            }, status=403)
                        
                        # Redirect to login page for regular requests
                        return redirect('login')
                        
                except User.DoesNotExist:
                    # User doesn't exist anymore, logout
                    logger.warning(
                        f"User with ID {request.user.pk} no longer exists. Logging out."
                    )
                    request.session.flush()
                    logout(request)
                    messages.error(request, 'Your account no longer exists.')
                    
                    # Handle AJAX requests differently
                    if request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.content_type == 'application/json':
                        from django.http import JsonResponse
                        return JsonResponse({
                            'error': 'Your account no longer exists.',
                            'redirect': '/login/',
                            'logout': True
                        }, status=403)
                    
                    return redirect('login')
                    
                except Exception as e:
                    # Log error but don't block the request
                    logger.error(f"Error in UserActiveMiddleware: {str(e)}")
        
        return self.get_response(request)

