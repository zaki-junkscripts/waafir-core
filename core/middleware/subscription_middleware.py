from django.shortcuts import redirect
from django.contrib import messages
from django.urls import reverse
from django.http import JsonResponse
from core.models import Subscription
from core.utils.profile_utils import get_active_business_profile
import logging

logger = logging.getLogger(__name__)

class SubscriptionMiddleware:
    """
    Middleware to enforce subscription limits and check subscription status
    """
    
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Skip middleware for certain paths
        skip_paths = [
            '/subscription/',
            '/admin/',
            '/api/stripe/webhook/',
            '/static/',
            '/media/',
            '/login/',
            '/logout/',
            '/register/',
            '/password-reset/',
            '/2fa/',
            '/onboarding/',
            '/home/',
        ]
        
        if any(request.path.startswith(path) for path in skip_paths):
            return self.get_response(request)
        
        # Only apply to authenticated users
        if not request.user.is_authenticated:
            return self.get_response(request)
        
        business_profile = get_active_business_profile(request)
        if not business_profile:
            return self.get_response(request)
        
        try:
            actual_business_profile = business_profile.business_profile
            # Skip subscription enforcement entirely for investors
            if hasattr(actual_business_profile, "is_investor") and actual_business_profile.is_investor():
                try:
                    request.subscription = actual_business_profile.subscription  # optional for templates
                except Subscription.DoesNotExist:
                    pass
                return self.get_response(request)

            subscription = actual_business_profile.subscription
        except (Subscription.DoesNotExist, AttributeError):
            # Only redirect if accessing subscription-required features
            # Don't redirect for most pages to allow onboarding to complete
            if self._requires_subscription(request.path):
                messages.warning(request, "Subscription required. Please choose a plan to continue using Waafir.")
                return redirect('subscription_management')
            return self.get_response(request)
        
        # Check subscription status
        if not subscription.is_active and not subscription.is_trial_active:
            if self._requires_subscription(request.path):
                if self._expects_json(request):
                    return JsonResponse({'error': 'Subscription expired', 'redirect': reverse('subscription_management')}, status=402)
                messages.error(request, "Your subscription has expired. Please renew to continue.")
                return redirect('subscription_management')
        
        # Add subscription info to request for use in views
        request.subscription = subscription
        
        return self.get_response(request)
    
    def _requires_subscription(self, path):
        """
        Check if the current path requires an active subscription
        """
        # Paths that require subscription
        subscription_required_paths = [
            '/dataroom/',
            '/transactions/',
            '/users/',
            '/investor/',
        ]
        
        # API endpoints that require subscription
        subscription_required_api_paths = [
            '/api/transactions/',
            '/api/documents/',
        ]
        
        for required_path in subscription_required_paths:
            if path.startswith(required_path):
                return True
        
        for required_path in subscription_required_api_paths:
            if path.startswith(required_path):
                return True
        
        return False

    def _expects_json(self, request):
        """Determine whether the request expects a JSON response"""
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return True
        accept = request.headers.get('Accept', '')
        if 'application/json' in accept:
            return True
        if request.path.startswith('/api/'):
            return True
        return False
