from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.conf import settings
import logging

from core.models import SubscriptionPlan, Subscription
from core.services.stripe_service import StripeService
from core.utils.profile_utils import get_active_business_profile
from core.utils.settings_helper import is_kyc_required

logger = logging.getLogger(__name__)

@login_required(login_url='login')
def onboarding_subscription(request):
    """
    MANDATORY subscription selection step in onboarding process
    Users must choose a plan to continue - no skipping allowed
    """
    # Check if user has completed previous steps
    if not request.user.has_business_profile:
        messages.error(request, "Please complete your business profile first.")
        return redirect('onboarding_step_one')
    
    if not request.user.nda_signed:
        messages.error(request, "Please accept the Terms of Use first.")
        return redirect('onboarding_step_two')
    
    # Check if this is an investor profile (no subscription needed)
    user_business_profile = get_active_business_profile(request)
    actual_business_profile = user_business_profile.business_profile if user_business_profile else None
    if actual_business_profile and actual_business_profile.is_investor():
            # Investors don't need subscription
            # Check if KYC is required before redirecting
            if actual_business_profile.requires_kyc:
                return redirect('onboarding_step_three')
            # KYC not required, complete onboarding
            request.user.update_onboarding_status()
            return redirect('dashboard')
    
    if actual_business_profile and actual_business_profile.owner_id != request.user.id:
        # Non-owner users shouldn't manage billing; mark onboarding complete and continue
        request.user.update_onboarding_status()
        messages.info(request, "Your organization's subscription is managed by the owner.")
        return redirect('dashboard')
    
    # Check if user already has a subscription
    if actual_business_profile:
        try:
            subscription = actual_business_profile.subscription
            if subscription:
                # User already has subscription, check if KYC is required
                if actual_business_profile.requires_kyc:
                    return redirect('onboarding_step_three')
                # KYC not required, complete onboarding
                request.user.update_onboarding_status()
                return redirect('dashboard')
        except Subscription.DoesNotExist:
            pass
    
    # Get available plans
    plans = SubscriptionPlan.objects.filter(is_active=True).order_by('monthly_price')
    
    # Get global KYC setting for template (stepper display)
    kyc_required_globally = is_kyc_required()
    
    # Check if user is investor (for stepper display)
    is_investor = actual_business_profile.is_investor() if actual_business_profile else False
    
    context = {
        'plans': plans,
        'stripe_public_key': settings.STRIPE_PUBLIC_KEY,
        'business_profile': user_business_profile,
        'is_mandatory': True,  # Flag to show this is mandatory
        'current_step': 3,
        'kyc_required_globally': kyc_required_globally,  # For stepper display
        'is_investor': is_investor,  # For stepper display
    }
    
    return render(request, 'onboarding/subscription.html', context)

@login_required(login_url='login')
@require_POST
def onboarding_create_checkout(request):
    """
    Create Stripe Checkout session during onboarding
    """
    user_business_profile = get_active_business_profile(request)
    if not user_business_profile:
        return JsonResponse({'error': 'No active business profile'}, status=400)
    
    price_id = request.POST.get('price_id')
    if not price_id:
        return JsonResponse({'error': 'Price ID required'}, status=400)
    
    # Verify the price ID exists in our plans
    try:
        plan = SubscriptionPlan.objects.get(stripe_price_id=price_id, is_active=True)
    except SubscriptionPlan.DoesNotExist:
        return JsonResponse({'error': 'Invalid plan selected'}, status=400)
    
    try:
        # get_active_business_profile returns UserBusinessProfile
        # We need to get the actual BusinessProfile object for Stripe service
        actual_business_profile = user_business_profile.business_profile
        if not actual_business_profile or actual_business_profile.owner_id != request.user.id:
            return JsonResponse({'error': 'Only organization owners can manage billing.'}, status=403)
        
        # Use onboarding-specific success URL
        success_url = request.build_absolute_uri('/onboarding/subscription/success/')
        cancel_url = request.build_absolute_uri('/onboarding/subscription/')
        
        session = StripeService.create_checkout_session(
            actual_business_profile.id,
            price_id,
            success_url,
            cancel_url
        )
        
        return JsonResponse({'checkout_url': session.url})
    
    except Exception as e:
        logger.error(f"Error creating checkout session during onboarding: {str(e)}")
        return JsonResponse({'error': 'Failed to create checkout session'}, status=500)

@login_required(login_url='login')
def onboarding_subscription_success(request):
    """
    Handle successful subscription creation during onboarding
    """
    messages.success(request, "Subscription created successfully! You can now continue with your profile setup.")
    
    # Check if KYC is required before redirecting
    user_business_profile = get_active_business_profile(request)
    actual_business_profile = user_business_profile.business_profile if user_business_profile else None
    
    if actual_business_profile and actual_business_profile.requires_kyc:
        return redirect('onboarding_step_three')
    
    # KYC not required, complete onboarding
    request.user.update_onboarding_status()
    return redirect('dashboard')

@login_required(login_url='login')
def onboarding_skip_subscription(request):
    """
    Allow users to skip subscription during onboarding (they can subscribe later)
    """
    messages.info(request, "You can subscribe later from your dashboard. Continuing with profile setup...")
    
    # Check if KYC is required before redirecting
    user_business_profile = get_active_business_profile(request)
    actual_business_profile = user_business_profile.business_profile if user_business_profile else None
    
    if actual_business_profile and actual_business_profile.requires_kyc:
        return redirect('onboarding_step_three')
    
    # KYC not required, complete onboarding
    request.user.update_onboarding_status()
    return redirect('dashboard')
