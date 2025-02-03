from django.shortcuts import redirect
from django.urls import resolve
from django.contrib import messages

class OnboardingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            current_url = resolve(request.path_info).url_name
            
            # List of URLs that don't require completed onboarding
            onboarding_urls = [
                'choose_user_type',
                'onboarding_step_one',
                'onboarding_step_two',
                'onboarding_step_three',
                'logout',
                'static',
                'media'
            ]
            
            # If user hasn't completed onboarding and tries to access non-onboarding URL
            if not request.user.is_onboarding_completed and current_url not in onboarding_urls:
                messages.info(request, 'Please complete the onboarding process to access the dashboard.')
                return redirect(request.user.current_onboarding_url)
            
            # If user tries to access wrong onboarding step
            if current_url in onboarding_urls and current_url != 'logout':
                correct_url = request.user.current_onboarding_url
                if current_url != correct_url and correct_url != 'home':
                    messages.info(request, 'Please complete the onboarding steps in order.')
                    return redirect(correct_url)
        
        response = self.get_response(request)
        return response 