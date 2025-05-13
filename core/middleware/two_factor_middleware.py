from django.shortcuts import redirect
import logging
from core.models import CustomUser, UserBusinessProfile

logger = logging.getLogger(__name__)

class TwoFactorMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.user.is_authenticated:
            return self.get_response(request)

        # Paths that should bypass 2FA check
        exempt_paths = [
            '/2fa/',
            '/logout/',
            '/login/',
            '/static/',
            '/media/',
            '/admin/login/',
            '/admin/2fa/',
            '/admin/2fa/resend/',
            '/register/',
            '/password-reset/',
            '/onboarding/',
        ]

        # Special handling for 2FA page to remove "Business profile not found" message
        if request.path.startswith('/2fa/'):
            # Clear any "Business profile not found" messages
            from django.contrib import messages
            storage = messages.get_messages(request)
            for message in list(storage):
                if "Business profile not found" in str(message):
                    logger.info(f"TwoFactorMiddleware - Removing 'Business profile not found' message for user {request.user.email}")
                    # Mark message as used
                    storage.used = True
                    break

        # Don't check 2FA for exempt paths
        if any(request.path.startswith(path) for path in exempt_paths):
            return self.get_response(request)
            
        # Special handling for admin paths
        if request.path.startswith('/admin/'):
            if request.user.is_staff or request.user.is_superuser:
                if request.user.two_factor_enabled and not request.session.get('2fa_verified'):
                    logger.info(f"Redirecting admin user {request.user.email} to 2FA verification")
                    return redirect('admin_2fa')
            else:
                # Non-staff users shouldn't access admin
                logger.warning(f"Non-staff user {request.user.email} attempted to access admin")
                return redirect('home')

        try:
            user = CustomUser.objects.get(pk=request.user.pk)
            
            # Check if active_business_profile_id is missing in session
            # Only do this for paths that aren't exempt and aren't already in the 2FA flow
            if not request.session.get('active_business_profile_id') and not request.path.startswith('/2fa/'):
                # Try to get the first business profile for this user
                try:
                    user_business_profile = UserBusinessProfile.objects.filter(
                        user=user
                    ).select_related('business_profile').first()
                    
                    if user_business_profile:
                        logger.info(f"TwoFactorMiddleware - Setting active business profile: {user_business_profile.id} for user {user.email}")
                        request.session['active_business_profile_id'] = str(user_business_profile.id)
                        request.session.save()
                except Exception as e:
                    logger.error(f"TwoFactorMiddleware - Error setting active business profile: {str(e)}")
            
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
