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

from core.models import SubscriptionPlan, Subscription, BusinessProfile, Dataroom
from core.services.stripe_service import StripeService
from core.utils.profile_utils import get_active_business_profile

logger = logging.getLogger(__name__)

@login_required(login_url='login')
def subscription_management(request):
    """
    Subscription management page - shows current subscription and available plans
    """
    user_business_profile = get_active_business_profile(request)
    if not user_business_profile:
        messages.error(request, "No active business profile found.")
        return redirect('home')
    
    actual_business_profile = user_business_profile.business_profile
    try:
        if actual_business_profile.owner_id != request.user.id:
            context = {
                'business_profile': user_business_profile,
                'subscription': None,
                'plans': [],
                'stripe_public_key': settings.STRIPE_PUBLIC_KEY,
                'owner_only': True,
            }
            return render(request, 'subscription/management.html', context, status=403)

        subscription = actual_business_profile.subscription
        
        # Sync live usage for display only (no DB writes)
        try:
            dataroom = Dataroom.objects.filter(business_profile=actual_business_profile).first()
            if dataroom:
                subscription.storage_used_bytes = dataroom.used_storage
        except Exception as e:
            logger.warning(f"Could not sync dataroom usage: {e}")

        # Sync counts for users and transactions to match Usage Details logic
        try:
            from core.models.transaction.transaction import Transaction
            subscription.transactions_count = Transaction.objects.filter(
                startup=actual_business_profile,
                status__in=['ACTIVE', 'COMPLETED']
            ).count()
            # Count all user profiles (owner, editor, viewer, etc.) - same as stripe_service logic
            subscription.users_count = actual_business_profile.user_profiles.all().count()
        except Exception as e:
            logger.warning(f"Could not sync usage counts: {e}")
    except Subscription.DoesNotExist:
        subscription = None
    
    # Get all active plans
    plans = SubscriptionPlan.objects.filter(is_active=True).order_by('monthly_price')
    
    # Get recent usage logs if subscription exists
    recent_logs = []
    if subscription:
        recent_logs = subscription.usage_logs.all()[:50]
    
    context = {
        'business_profile': user_business_profile,
        'subscription': subscription,
        'plans': plans,
        'stripe_public_key': settings.STRIPE_PUBLIC_KEY,
        'owner_only': False,
        'recent_logs': recent_logs,
    }
    
    # Handle AJAX requests
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return render(request, 'subscription/management.html', context)
    
    return render(request, 'subscription/management.html', context)

@login_required(login_url='login')
@require_POST
def create_checkout_session(request):
    """
    Create Stripe Checkout session for new subscription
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
@require_POST
def create_portal_session(request):
    """
    Create Stripe Customer Portal session for subscription management
    """
    user_business_profile = get_active_business_profile(request)
    if not user_business_profile:
        return JsonResponse({'error': 'No active business profile'}, status=400)
    
    try:
        # get_active_business_profile returns UserBusinessProfile
        # We need to get the actual BusinessProfile object
        actual_business_profile = user_business_profile.business_profile
        if not actual_business_profile or actual_business_profile.owner_id != request.user.id:
            return JsonResponse({'error': 'Only organization owners can access the billing portal.'}, status=403)
        subscription = actual_business_profile.subscription
        
        # Use the full absolute URL to ensure proper redirect from Stripe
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
        # Sync live usage for display (storage + transaction count + users)
        dataroom = Dataroom.objects.filter(business_profile=actual_business_profile).first()
        if dataroom:
            subscription.storage_used_bytes = dataroom.used_storage
        try:
            from core.models.transaction.transaction import Transaction
            subscription.transactions_count = Transaction.objects.filter(
                startup=actual_business_profile,
                status__in=['ACTIVE', 'COMPLETED']
            ).count()
            # Count all user profiles (owner, editor, viewer, etc.) - same logic as Overview
            subscription.users_count = actual_business_profile.user_profiles.all().count()
        except Exception:
            pass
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
    
    # Handle AJAX requests
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return render(request, 'subscription/usage_details.html', context)
    
    return render(request, 'subscription/usage_details.html', context)

@login_required(login_url='login')
def plan_comparison(request):
    """
    Show detailed plan comparison
    """
    business_profile = get_active_business_profile(request)
    subscription = None
    
    if business_profile:
        try:
            actual_business_profile = business_profile.business_profile
            subscription = actual_business_profile.subscription
            # Sync live usage for display
            dataroom = Dataroom.objects.filter(business_profile=actual_business_profile).first()
            if dataroom:
                subscription.storage_used_bytes = dataroom.used_storage
            try:
                from core.models.transaction.transaction import Transaction
                subscription.transactions_count = Transaction.objects.filter(
                    startup=actual_business_profile,
                    status__in=['ACTIVE', 'COMPLETED']
                ).count()
            except Exception:
                pass
        except Subscription.DoesNotExist:
            subscription = None
    
    plans = SubscriptionPlan.objects.filter(is_active=True).order_by('monthly_price')
    
    context = {
        'business_profile': business_profile,
        'subscription': subscription,
        'plans': plans,
        'stripe_public_key': settings.STRIPE_PUBLIC_KEY,
    }
    
    # Handle AJAX requests
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return render(request, 'subscription/plan_comparison.html', context)
    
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
    
    # Handle AJAX requests
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return render(request, 'subscription/billing_history.html', context)
    
    return render(request, 'subscription/billing_history.html', context)

@login_required(login_url='login')
def fetch_invoices(request):
    """
    Fetch invoices from Stripe for the current subscription
    """
    business_profile = get_active_business_profile(request)
    if not business_profile:
        return JsonResponse({'error': 'No active business profile'}, status=400)
    
    try:
        actual_business_profile = business_profile.business_profile
        subscription = actual_business_profile.subscription
        
        # Fetch invoices from Stripe
        invoices_data = StripeService.get_customer_invoices(subscription.stripe_customer_id)
        
        return JsonResponse(invoices_data)
    
    except Subscription.DoesNotExist:
        return JsonResponse({'error': 'No active subscription found'}, status=400)
    except Exception as e:
        logger.error(f"Error fetching invoices: {str(e)}")
        return JsonResponse({'error': 'Failed to fetch invoices'}, status=500)
