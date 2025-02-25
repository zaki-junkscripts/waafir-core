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
        
        exempt_urls = ['logout', 'static', 'media', 'two_factor_verification', 'resend_otp', 'company_choice']
        if current_url in exempt_urls:
            return self.get_response(request)

        if not request.user.is_authenticated:
            return self.get_response(request)
            
        # List of URLs that don't require completed onboarding
        onboarding_urls = [
            'onboarding_step_one',
            'onboarding_step_two',
            'onboarding_step_three',
            'join_company',
            'join_company_with_nda'
        ]
        
        # Handle onboarding flow for authenticated users
        if request.user.is_onboarding_completed:
            # Allow access to all URLs after onboarding is completed
            return self.get_response(request)
            
        # If user is in onboarding process
        if current_url in onboarding_urls or current_url == 'home':
            # Check for invitation flow first
            if request.session.get('invitation_info'):
                # If user has invitation info and is not on an allowed invitation page, redirect to company choice
                invitation_urls = ['company_choice', 'join_company', 'join_company_with_nda', 'onboarding_step_two']
                if current_url not in invitation_urls:
                    logger.info("Redirecting user with invitation to company choice")
                    return redirect('company_choice')
                return self.get_response(request)
            else:
                # Regular onboarding flow
                correct_url = request.user.current_onboarding_url
                if current_url != correct_url:
                    logger.info(f"Redirecting user to correct onboarding step: {correct_url}")
                    messages.info(request, 'Please complete the onboarding steps in order.')
                    return redirect(correct_url)
            return self.get_response(request)
        
        # If trying to access non-onboarding URL during onboarding
        logger.info(f"User attempting to access {current_url} before completing onboarding")
        messages.info(request, 'Please complete the onboarding process to access the dashboard.')
        
        # If user has invitation, send them to company choice
        if request.session.get('invitation_info'):
            return redirect('company_choice')
            
        return redirect(request.user.current_onboarding_url)
            
