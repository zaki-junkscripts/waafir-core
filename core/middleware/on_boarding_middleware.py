from django.shortcuts import redirect
from django.urls import resolve
from django.contrib import messages
import logging

logger = logging.getLogger(__name__)

class OnboardingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.logger = logging.getLogger(__name__)

    def __call__(self, request):
        try:
            current_url = resolve(request.path_info).url_name
        except:
            current_url = None
        
        # Always allow these URLs
        exempt_urls = ['logout', 'static', 'media', 'two_factor_verification', 'resend_otp', 'login', 'register']
        if current_url in exempt_urls:
            return self.get_response(request)

        if not request.user.is_authenticated:
            return self.get_response(request)
            
        # For admin users:
        if request.user.is_staff or request.user.is_superuser:
            # If accessing admin pages, bypass all restrictions
            if request.path.startswith('/admin/'):
                return self.get_response(request)
            
        # If trying to access admin pages without being staff/admin, redirect to home
        if request.path.startswith('/admin/') and not (request.user.is_staff or request.user.is_superuser):
            messages.error(request, 'You do not have permission to access the admin area.')
            return redirect('home')
            
        # URLs that are part of the onboarding process
        onboarding_urls = [
            'onboarding_step_one',
            'onboarding_step_two',
            'onboarding_step_three',  # Keep this as an accessible URL but not mandatory
            'company_choice',
            'join_company'
        ]
        
        # Always allow KYC/AML step, even if onboarding is completed
        # This enables users to complete their profile later
        if current_url == 'onboarding_step_three':
            return self.get_response(request)
        
        # If mandatory onboarding is completed, clean up any leftover session data and allow access
        if request.user.is_onboarding_completed:
            if 'invitation_info' in request.session:
                del request.session['invitation_info']
            if 'pending_company_join' in request.session:
                del request.session['pending_company_join']
            return self.get_response(request)
            
        # If user has an invitation, handle the invitation flow
        if request.session.get('invitation_info'):
            self.logger.info(f"User has invitation info in session, current URL: {current_url}")
            invitation_urls = ['company_choice', 'join_company', 'two_factor_verification']
            
            # If on company choice page or joining company, allow
            if current_url in invitation_urls:
                self.logger.info(f"Allowing access to invitation-related page: {current_url}")
                return self.get_response(request)
                
            # For any other page, redirect to company choice
            self.logger.info(f"Redirecting to company choice from: {current_url}")
            return redirect('company_choice')
            
        # Check the current onboarding step from user model
        current_step = request.user.current_onboarding_step
        
        # Enforce step progression
        if current_step == 'step_one' and current_url != 'onboarding_step_one':
            self.logger.info(f"Redirecting to onboarding step one from: {current_url}")
            return redirect('onboarding_step_one')
        elif current_step == 'step_two' and current_url != 'onboarding_step_two':
            self.logger.info(f"Redirecting to onboarding step two from: {current_url}")
            return redirect('onboarding_step_two')
        
        return self.get_response(request)
