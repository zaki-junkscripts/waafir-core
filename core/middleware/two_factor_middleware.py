from django.shortcuts import redirect
import logging
from core.models import CustomUser

logger = logging.getLogger(__name__)

class TwoFactorMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.user.is_authenticated:
            return self.get_response(request)

        # Paths that should bypass 2FA check
        exempt_paths = [
            '/2fa/',  # Using direct path instead of reverse()
            '/logout/',
            '/login/',
            '/static/',
            '/media/',
            '/admin/',
            '/register/',
            '/password-reset/',
            '/onboarding/',
        ]

        # Don't check 2FA for exempt paths
        if any(request.path.startswith(path) for path in exempt_paths):
            return self.get_response(request)

        try:
            user = CustomUser.objects.get(pk=request.user.pk)
            
            # If 2FA is enabled and not verified, redirect to 2FA page
            if user.two_factor_enabled and not request.session.get('2fa_verified'):
                logger.info(f"Redirecting user {user.email} to 2FA verification")
                # Clear any existing OTP session data for security
                request.session.pop('2fa_verified', None)
                return redirect('/2fa/')  # Using direct path instead of URL name
                
        except Exception as e:
            # Log the error and force logout for security
            logger.error(f"2FA Middleware error: {str(e)}")
            request.session.flush()
            return redirect('login')

        return self.get_response(request)
