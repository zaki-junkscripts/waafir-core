from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse
from django.conf import settings
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
# Removed unused imports
import stripe
import json
import logging

from core.models import SubscriptionPlan, Subscription, BusinessProfile
from core.services.stripe_service import StripeService
from core.utils.profile_utils import get_active_business_profile

logger = logging.getLogger(__name__)

@login_required(login_url='login')
def subscription_management(request):
    """
    Subscription management page - shows current subscription and available plans
    """
    business_profile = get_active_business_profile(request)
    if not business_profile:
        messages.error(request, "No active business profile found.")
        return redirect('home')
    
    try:
        # get_active_business_profile returns UserBusinessProfile
        # We need to get the actual BusinessProfile object
        actual_business_profile = business_profile.business_profile
        subscription = actual_business_profile.subscription
    except Subscription.DoesNotExist:
        subscription = None
    
    # Get all active plans
    plans = SubscriptionPlan.objects.filter(is_active=True).order_by('monthly_price')
    
    context = {
        'business_profile': business_profile,
        'subscription': subscription,
        'plans': plans,
        'stripe_public_key': settings.STRIPE_PUBLIC_KEY,
    }
    
    return render(request, 'subscription/management.html', context)

@login_required(login_url='login')
@require_POST
def create_checkout_session(request):
    """
    Create Stripe Checkout session for new subscription
    """
    business_profile = get_active_business_profile(request)
    if not business_profile:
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
        actual_business_profile = business_profile.business_profile

        # If a subscription already exists, route to Stripe Customer Portal
        # so that plan changes are prorated correctly by Stripe
        try:
            existing_subscription = actual_business_profile.subscription
        except Subscription.DoesNotExist:
            existing_subscription = None

        if existing_subscription and existing_subscription.stripe_customer_id:
            return_url = request.build_absolute_uri('/subscription/')
            portal_session = StripeService.create_customer_portal_session(
                existing_subscription.stripe_customer_id,
                return_url
            )
            return JsonResponse({'portal_url': portal_session.url})

        # No subscription yet → create a new Checkout Session
        success_url = request.build_absolute_uri('/subscription/success/')
        cancel_url = request.build_absolute_uri('/subscription/')
        session = StripeService.create_checkout_session(
            actual_business_profile.id,
            price_id,
            success_url,
            cancel_url
        )
        return JsonResponse({'checkout_url': session.url})
    
    except Exception as e:
        logger.error(f"Error creating checkout session: {str(e)}")
        return JsonResponse({'error': 'Failed to create checkout session'}, status=500)

@login_required(login_url='login')
def create_portal_session(request):
    """
    Create Stripe Customer Portal session for subscription management
    """
    business_profile = get_active_business_profile(request)
    if not business_profile:
        return JsonResponse({'error': 'No active business profile'}, status=400)
    
    try:
        # get_active_business_profile returns UserBusinessProfile
        # We need to get the actual BusinessProfile object
        actual_business_profile = business_profile.business_profile
        subscription = actual_business_profile.subscription
        return_url = request.build_absolute_uri('/subscription/')
        
        session = StripeService.create_customer_portal_session(
            subscription.stripe_customer_id,
            return_url
        )
        
        return JsonResponse({'portal_url': session.url})
    
    except Subscription.DoesNotExist:
        return JsonResponse({'error': 'No active subscription found'}, status=400)
    except Exception as e:
        logger.error(f"Error creating portal session: {str(e)}")
        return JsonResponse({'error': 'Failed to create portal session'}, status=500)

# Webhook handling moved to dedicated stripe_webhook.py file

@login_required(login_url='login')
def subscription_success(request):
    """
    Handle successful subscription creation/update
    Check if subscription exists, if not, wait for webhook processing
    """
    business_profile = get_active_business_profile(request)
    if not business_profile:
        messages.error(request, "No active business profile found.")
        return redirect('home')
    
    try:
        # get_active_business_profile returns UserBusinessProfile
        # We need to get the actual BusinessProfile object
        actual_business_profile = business_profile.business_profile
        subscription = actual_business_profile.subscription
        messages.success(request, "Subscription updated successfully!")
        return redirect('subscription_management')
    except Subscription.DoesNotExist:
        # Subscription doesn't exist yet - webhook might not have processed
        messages.info(request, "Payment successful! Your subscription is being processed. Please wait a moment and refresh the page.")
        return redirect('subscription_management')

@login_required(login_url='login')
def subscription_canceled(request):
    """
    Handle canceled subscription creation
    """
    messages.info(request, "Subscription creation was canceled.")
    return redirect('subscription_management')

@login_required(login_url='login')
def usage_details(request):
    """
    Show detailed usage information for current subscription
    """
    business_profile = get_active_business_profile(request)
    if not business_profile:
        messages.error(request, "No active business profile found.")
        return redirect('home')
    
    try:
        # get_active_business_profile returns UserBusinessProfile
        # We need to get the actual BusinessProfile object
        actual_business_profile = business_profile.business_profile
        subscription = actual_business_profile.subscription
    except Subscription.DoesNotExist:
        messages.error(request, "No active subscription found.")
        return redirect('subscription_management')
    
    # Get recent usage logs
    recent_logs = subscription.usage_logs.all()[:50]
    
    context = {
        'business_profile': business_profile,
        'subscription': subscription,
        'recent_logs': recent_logs,
    }
    
    return render(request, 'subscription/usage_details.html', context)

@login_required(login_url='login')
def plan_comparison(request):
    """
    Show detailed plan comparison
    """
    plans = SubscriptionPlan.objects.filter(is_active=True).order_by('monthly_price')
    
    context = {
        'plans': plans,
    }
    
    return render(request, 'subscription/plan_comparison.html', context)

@login_required(login_url='login')
def billing_history(request):
    """
    Show billing history (placeholder - would need to fetch from Stripe)
    """
    business_profile = get_active_business_profile(request)
    if not business_profile:
        messages.error(request, "No active business profile found.")
        return redirect('home')
    
    try:
        # get_active_business_profile returns UserBusinessProfile
        # We need to get the actual BusinessProfile object
        actual_business_profile = business_profile.business_profile
        subscription = actual_business_profile.subscription
    except Subscription.DoesNotExist:
        messages.error(request, "No active subscription found.")
        return redirect('subscription_management')
    
    # In a real implementation, you would fetch invoices from Stripe
    # For now, we'll show a placeholder
    context = {
        'business_profile': business_profile,
        'subscription': subscription,
        'invoices': [],  # Would be populated from Stripe API
    }
    
    return render(request, 'subscription/billing_history.html', context)
