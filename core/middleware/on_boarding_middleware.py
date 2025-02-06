from django.shortcuts import redirect
from django.urls import resolve
from django.contrib import messages
import logging

logger = logging.getLogger(__name__)

class OnboardingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            current_url = resolve(request.path_info).url_name
        except:
            current_url = None
        
        # List of URLs that are accessible without authentication
        public_urls = [
            'login',
            'register',
            'password_reset',
            'password_reset_done',
            'password_reset_confirm',
            'password_reset_complete',
            'logout',
            'two_factor_verification',  # Allow 2FA verification
            'resend_otp',              # Allow OTP resend
        ]
        
        # List of URLs that don't require completed onboarding
        onboarding_urls = [
            'onboarding_step_one',
            'onboarding_step_two',
            'onboarding_step_three',
            'logout',
            'two_factor_verification',  # Allow 2FA during onboarding
            'resend_otp',              # Allow OTP resend during onboarding
        ]
        
        # Allow access to public URLs and static files without authentication
        if not current_url or current_url in public_urls or request.path.startswith(('/static/', '/media/', '/admin/')):
            return self.get_response(request)
            
        if request.user.is_authenticated:
            # If user has completed onboarding, allow access to all URLs except onboarding
            if request.user.is_onboarding_completed:
                if current_url in ['onboarding_step_one', 'onboarding_step_two', 'onboarding_step_three']:
                    return redirect('home')
                return self.get_response(request)
                
            # If user is in onboarding process
            if current_url in onboarding_urls or current_url == 'home':
                # Check if trying to access the correct step
                correct_url = request.user.current_onboarding_url
                if current_url != correct_url and current_url not in ['two_factor_verification', 'resend_otp']:
                    messages.info(request, 'Please complete the onboarding steps in order.')
                    return redirect(correct_url)
                return self.get_response(request)
            else:
                # If trying to access non-onboarding URL during onboarding
                messages.info(request, 'Please complete the onboarding process to access the dashboard.')
                return redirect(request.user.current_onboarding_url)
        else:
            # Redirect unauthenticated users to login
            if current_url not in public_urls:
                messages.info(request, 'Please log in to access this page.')
                return redirect('login')
        
        return self.get_response(request)
    