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
        
        exempt_urls = ['logout', 'static', 'media', 'two_factor_verification', 'resend_otp']
        if current_url in exempt_urls:
            return self.get_response(request)

        if not request.user.is_authenticated:
            return self.get_response(request)
            
        # List of URLs that don't require completed onboarding
        onboarding_urls = [
            'onboarding_step_one',
            'onboarding_step_two',
            'onboarding_step_three',
        ]
        
        # Handle onboarding flow for authenticated users
        if request.user.is_onboarding_completed:
            # Allow access to all URLs after onboarding is completed
            return self.get_response(request)
            
        # If user is in onboarding process
        if current_url in onboarding_urls or current_url == 'home':
            # Check if trying to access the correct step
            correct_url = request.user.current_onboarding_url
            if current_url != correct_url:
                logger.info(f"Redirecting user to correct onboarding step: {correct_url}")
                messages.info(request, 'Please complete the onboarding steps in order.')
                return redirect(correct_url)
            return self.get_response(request)
        
        # If trying to access non-onboarding URL during onboarding
        logger.info(f"User attempting to access {current_url} before completing onboarding")
        messages.info(request, 'Please complete the onboarding process to access the dashboard.')
        return redirect(request.user.current_onboarding_url)
            
