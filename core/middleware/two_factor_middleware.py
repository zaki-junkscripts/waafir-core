from django.shortcuts import redirect
from django.urls import resolve
import logging
from django.urls import Resolver404

logger = logging.getLogger(__name__)

class TwoFactorMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def is_path_exempt(self, path):
        """Helper method to check if a path should bypass 2FA"""
        # First check exact path matches
        if path == '/2fa/' or path == '/2fa/resend/':
            logger.info(f"2FA Middleware - Path {path} is 2FA related, exempt")
            return True

        # Then check static and admin paths
        if path.startswith(('/static/', '/media/', '/admin/')):
            logger.info(f"2FA Middleware - Path {path} is static/admin, exempt")
            return True

        try:
            # Get the resolved URL name
            resolved = resolve(path)
            url_name = resolved.url_name
            logger.info(f"2FA Middleware - Resolved path {path} to URL name: {url_name}")

            # List of URL names that bypass 2FA
            exempt_urls = {
                'two_factor_verification',
                'resend_otp',
                'logout',
                'login',
                'register',
                'password_reset',
                'password_reset_done',
                'password_reset_confirm',
                'password_reset_complete',
                'admin:login',
                'onboarding_step_one',
                'onboarding_step_two',
                'onboarding_step_three',
            }

            is_exempt = url_name in exempt_urls
            logger.info(f"2FA Middleware - Path {path} exempt status: {is_exempt}")
            return is_exempt

        except Resolver404:
            return False

    def __call__(self, request):
        # Always let unauthenticated users through
        if not request.user.is_authenticated:
            return self.get_response(request)

        # Skip 2FA check if user hasn't completed onboarding
        if hasattr(request.user, 'is_onboarding_completed') and not request.user.is_onboarding_completed:
            return self.get_response(request)

        # Check if path is exempt from 2FA
        if self.is_path_exempt(request.path):
            return self.get_response(request)

        # If 2FA is not enabled for the user, let them through
        if not request.user.two_factor_enabled:
            return self.get_response(request)

        # If user is already verified, let them through
        if request.session.get('2fa_verified', False):
            return self.get_response(request)

        # At this point, user needs 2FA verification
        return redirect('two_factor_verification')