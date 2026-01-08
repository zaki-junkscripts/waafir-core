import stripe
import datetime
from django.conf import settings
from django.utils import timezone
from core.models import Subscription, SubscriptionPlan, BusinessProfile
import logging
from django.core.cache import cache

logger = logging.getLogger(__name__)

# Initialize Stripe with proper error handling
try:
    stripe.api_key = settings.STRIPE_SECRET_KEY
    logger.info(f"Stripe initialized with key: {stripe.api_key[:7]}...")
except Exception as e:
    logger.error(f"Failed to initialize Stripe: {str(e)}")
    raise

# Validate Stripe configuration
if not stripe.api_key or stripe.api_key == 'None':
    logger.error("STRIPE_SECRET_KEY is not configured in settings")
    raise ValueError("STRIPE_SECRET_KEY must be set in environment variables")

class StripeService:
    """Service class for handling Stripe API interactions"""
    
    @staticmethod
    def create_checkout_session(business_profile_id, price_id, success_url, cancel_url):
        """
        Create Stripe Checkout session for new subscription
        
        Args:
            business_profile_id: UUID of the business profile
            price_id: Stripe price ID for the subscription plan
            success_url: URL to redirect after successful payment
            cancel_url: URL to redirect if payment is cancelled
            
        Returns:
            stripe.checkout.Session: The created checkout session
        """
        try:
            # Ensure Stripe is properly initialized
            if not stripe.api_key:
                stripe.api_key = settings.STRIPE_SECRET_KEY
                logger.info("Reinitialized Stripe API key")
            
            business_profile = BusinessProfile.objects.get(id=business_profile_id)
            
            # Create or get Stripe customer
            customer = stripe.Customer.create(
                email=business_profile.owner.email,
                name=business_profile.company_name,
                metadata={
                    'business_profile_id': str(business_profile_id)
                }
            )
            
            # Create checkout session (no trial)
            session = stripe.checkout.Session.create(
                customer=customer.id,
                payment_method_types=['card'],
                line_items=[{
                    'price': price_id,
                    'quantity': 1,
                }],
                mode='subscription',
                success_url=success_url,
                cancel_url=cancel_url,
                payment_method_collection='if_required',
                metadata={
                    'business_profile_id': str(business_profile_id)
                },
                allow_promotion_codes=True,
                billing_address_collection='auto',
                subscription_data={
                    'metadata': {
                        'business_profile_id': str(business_profile_id)
                    }
                }
            )
            
            logger.info(f"Created checkout session for business profile {business_profile_id}")
            return session
            
        except BusinessProfile.DoesNotExist:
            logger.error(f"Business profile not found: {business_profile_id}")
            raise ValueError("Business profile not found")
        except stripe.error.StripeError as e:
            logger.error(f"Stripe error creating checkout session: {str(e)}")
            raise
        except AttributeError as e:
            logger.error(f"Attribute error creating checkout session: {str(e)}")
            logger.error(f"Stripe API key status: {hasattr(stripe, 'api_key')}")
            raise ValueError(f"Stripe configuration error: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error creating checkout session: {str(e)}")
            raise
    
    @staticmethod
    def create_customer_portal_session(customer_id, return_url):
        """
        Create Stripe Customer Portal session for subscription management
        
        Args:
            customer_id: Stripe customer ID
            return_url: URL to return to after portal session
            
        Returns:
            stripe.billing_portal.Session: The created portal session
        """
        try:
            session = stripe.billing_portal.Session.create(
                customer=customer_id,
                return_url=return_url,
            )
            
            logger.info(f"Created customer portal session for customer {customer_id}")
            return session
            
        except stripe.error.StripeError as e:
            logger.error(f"Stripe error creating portal session: {str(e)}")
            raise
        except Exception as e:
            logger.error(f"Unexpected error creating portal session: {str(e)}")
            raise
    
    @staticmethod
    def get_customer_invoices(customer_id, limit=100):
        """
        Fetch invoices from Stripe for a customer
        
        Args:
            customer_id: Stripe customer ID
            limit: Maximum number of invoices to fetch (default 100)
            
        Returns:
            dict: Dictionary with invoice data including totals
        """
        try:
            # Fetch invoices from Stripe
            invoices = stripe.Invoice.list(
                customer=customer_id,
                limit=limit
            )
            
            # Calculate totals
            total_paid = 0
            total_pending = 0
            
            invoice_list = []
            for invoice in invoices.data:
                invoice_dict = {
                    'id': invoice.id,
                    'number': invoice.number or invoice.id,
                    'status': invoice.status,
                    'amount': invoice.amount_paid if invoice.status == 'paid' else invoice.amount_due,
                    'created': invoice.created,
                    'due_date': invoice.due_date,
                    'description': invoice.lines.data[0].description if invoice.lines.data else 'Subscription',
                    'invoice_pdf': invoice.invoice_pdf,
                    'hosted_invoice_url': invoice.hosted_invoice_url,
                }
                invoice_list.append(invoice_dict)
                
                if invoice.status == 'paid':
                    total_paid += invoice.amount_paid
                elif invoice.status == 'open':
                    total_pending += invoice.amount_due
            
            logger.info(f"Fetched {len(invoice_list)} invoices for customer {customer_id}")
            
            return {
                'invoices': invoice_list,
                'total_paid': total_paid,
                'total_pending': total_pending,
            }
            
        except stripe.error.StripeError as e:
            logger.error(f"Stripe error fetching invoices: {str(e)}")
            raise
        except Exception as e:
            logger.error(f"Unexpected error fetching invoices: {str(e)}")
            raise
    
    @staticmethod
    def handle_webhook(event):
        """
        Handle Stripe webhook events
        
        Args:
            event: Stripe webhook event object
            
        Returns:
            The result of the webhook handler
        """
        try:
            event_type = event['type']
            logger.info(f"Processing Stripe webhook: {event_type}")
            logger.info(f"Event ID: {event.get('id', 'unknown')}")
            event_id = event.get('id')
            if event_id:
                cache_key = f"stripe_evt_{event_id}"
                if cache.get(cache_key):
                    logger.info(f"Skipping already-processed Stripe event {event_id}")
                    return None
            
            if event_type == 'checkout.session.completed':
                logger.info("Handling checkout.session.completed event")
                result = StripeService._handle_checkout_completed(event['data']['object'])
                if event_id:
                    cache.set(cache_key, True, timeout=60 * 60 * 24)  # 24 hours
                return result
            elif event_type == 'customer.subscription.updated':
                logger.info("Handling customer.subscription.updated event")
                result = StripeService._handle_subscription_updated(event['data']['object'])
                if event_id:
                    cache.set(cache_key, True, timeout=60 * 60 * 24)
                return result
            elif event_type == 'customer.subscription.deleted':
                logger.info("Handling customer.subscription.deleted event")
                result = StripeService._handle_subscription_deleted(event['data']['object'])
                if event_id:
                    cache.set(cache_key, True, timeout=60 * 60 * 24)
                return result
            elif event_type in ('invoice.payment_failed', 'invoice_payment.failed'):
                logger.info("Handling invoice.payment_failed event")
                result = StripeService._handle_payment_failed(event['data']['object'])
                if event_id:
                    cache.set(cache_key, True, timeout=60 * 60 * 24)
                return result
            elif event_type in ('invoice.payment_succeeded', 'invoice_payment.succeeded', 'invoice_payment.paid'):
                logger.info("Handling invoice.payment_succeeded event")
                result = StripeService._handle_payment_succeeded(event['data']['object'])
                if event_id:
                    cache.set(cache_key, True, timeout=60 * 60 * 24)
                return result
            else:
                logger.info(f"Unhandled webhook event type: {event_type}")
                return None
                
        except Exception as e:
            logger.error(f"Error handling webhook {event.get('type', 'unknown')}: {str(e)}")
            logger.error(f"Event data: {event}")
            raise
    
    @staticmethod
    def _handle_checkout_completed(session):
        """
        Handle successful checkout completion
        
        Args:
            session: Stripe checkout session object
            
        Returns:
            Subscription: The created or updated subscription object
        """
        try:
            logger.info(f"Processing checkout completion for session: {session.get('id', 'unknown')}")
            business_profile_id = session['metadata']['business_profile_id']
            logger.info(f"Business profile ID: {business_profile_id}")
            
            business_profile = BusinessProfile.objects.get(id=business_profile_id)
            logger.info(f"Found business profile: {business_profile.company_name}")
            
            # Check if subscription ID exists
            if not session.get('subscription'):
                logger.error("No subscription ID in checkout session")
                logger.error(f"Session data: {session}")
                raise ValueError("No subscription ID in checkout session")
            
            logger.info(f"Subscription ID: {session['subscription']}")
            
            # Get subscription details from Stripe
            subscription = stripe.Subscription.retrieve(session['subscription'])
            logger.info(f"Retrieved subscription from Stripe: {subscription['id']}")
            
            # Get the price ID from the subscription
            price_id = subscription['items']['data'][0]['price']['id']
            logger.info(f"Price ID: {price_id}")
            
            # Get or create subscription plan
            try:
                plan = SubscriptionPlan.objects.get(stripe_price_id=price_id)
                logger.info(f"Found subscription plan: {plan.name}")
            except SubscriptionPlan.DoesNotExist:
                logger.error(f"Subscription plan not found for price ID: {price_id}")
                raise ValueError(f"Subscription plan not found for price ID: {price_id}")
            
            # Create or update subscription record
            subscription_obj, created = Subscription.objects.update_or_create(
                business_profile=business_profile,
                defaults={
                    'stripe_customer_id': session['customer'],
                    'stripe_subscription_id': subscription['id'],
                    'stripe_price_id': price_id,
                    'plan': plan,
                    'status': subscription['status'],
                    'current_period_start': datetime.datetime.fromtimestamp(
                        subscription['current_period_start'], tz=datetime.timezone.utc
                    ),
                    'current_period_end': datetime.datetime.fromtimestamp(
                        subscription['current_period_end'], tz=datetime.timezone.utc
                    ),
                    'trial_start': datetime.datetime.fromtimestamp(
                        subscription['trial_start'], tz=datetime.timezone.utc
                    ) if subscription['trial_start'] else None,
                    'trial_end': datetime.datetime.fromtimestamp(
                        subscription['trial_end'], tz=datetime.timezone.utc
                    ) if subscription['trial_end'] else None,
                }
            )
            
            logger.info(f"Subscription record {'created' if created else 'updated'}: {subscription_obj.id}")
            
            # Update usage counters from current dataroom state
            StripeService._sync_usage_from_dataroom(subscription_obj)
            
            action = "created" if created else "updated"
            logger.info(f"Subscription {action} for business profile {business_profile_id}")
            return subscription_obj
            
        except BusinessProfile.DoesNotExist:
            logger.error(f"Business profile not found: {business_profile_id}")
            raise
        except Exception as e:
            logger.error(f"Error handling checkout completion: {str(e)}")
            logger.error(f"Session data: {session}")
            raise
    
    @staticmethod
    def _handle_subscription_updated(subscription_data):
        """
        Handle subscription updates from Stripe
        
        Args:
            subscription_data: Stripe subscription object
            
        Returns:
            Subscription: The updated subscription object
        """
        try:
            subscription = Subscription.objects.get(
                stripe_subscription_id=subscription_data['id']
            )
            
            # Update subscription details safely (fields may be omitted in some events)
            if 'status' in subscription_data:
                subscription.status = subscription_data['status']

            current_period_start = subscription_data.get('current_period_start')
            if current_period_start:
                subscription.current_period_start = datetime.datetime.fromtimestamp(
                    current_period_start, tz=datetime.timezone.utc
                )

            current_period_end = subscription_data.get('current_period_end')
            if current_period_end:
                subscription.current_period_end = datetime.datetime.fromtimestamp(
                    current_period_end, tz=datetime.timezone.utc
                )

            # Update trial information if present
            trial_start = subscription_data.get('trial_start')
            if trial_start:
                subscription.trial_start = datetime.datetime.fromtimestamp(
                    trial_start, tz=datetime.timezone.utc
                )

            trial_end = subscription_data.get('trial_end')
            if trial_end:
                subscription.trial_end = datetime.datetime.fromtimestamp(
                    trial_end, tz=datetime.timezone.utc
                )
            
            # Handle plan changes (upgrades/downgrades)
            if 'items' in subscription_data and subscription_data['items']['data']:
                new_price_id = subscription_data['items']['data'][0]['price']['id']
                if new_price_id != subscription.stripe_price_id:
                    try:
                        new_plan = SubscriptionPlan.objects.get(stripe_price_id=new_price_id)
                        subscription.plan = new_plan
                        subscription.stripe_price_id = new_price_id
                        logger.info(f"Updated subscription plan to: {new_plan.name}")
                    except SubscriptionPlan.DoesNotExist:
                        logger.error(f"Subscription plan not found for price ID: {new_price_id}")
            
            subscription.save()
            
            logger.info(f"Subscription updated: {subscription_data['id']}")
            return subscription
            
        except Subscription.DoesNotExist:
            logger.warning(f"Subscription not found: {subscription_data['id']}")
            return None
        except Exception as e:
            logger.error(f"Error handling subscription update: {str(e)}")
            raise
    
    @staticmethod
    def _handle_subscription_deleted(subscription_data):
        """
        Handle subscription cancellation from Stripe
        
        Args:
            subscription_data: Stripe subscription object
            
        Returns:
            Subscription: The cancelled subscription object
        """
        try:
            subscription = Subscription.objects.get(
                stripe_subscription_id=subscription_data['id']
            )
            
            subscription.status = 'canceled'
            subscription.save()
            
            logger.info(f"Subscription canceled: {subscription_data['id']}")
            return subscription
            
        except Subscription.DoesNotExist:
            logger.warning(f"Subscription not found: {subscription_data['id']}")
            return None
        except Exception as e:
            logger.error(f"Error handling subscription deletion: {str(e)}")
            raise
    
    @staticmethod
    def _handle_payment_failed(invoice_data):
        """
        Handle failed payment from Stripe
        
        Args:
            invoice_data: Stripe invoice object
            
        Returns:
            Subscription: The subscription with failed payment
        """
        try:
            subscription = Subscription.objects.get(
                stripe_subscription_id=invoice_data['subscription']
            )
            
            subscription.status = 'past_due'
            subscription.save()
            
            logger.warning(f"Payment failed for subscription: {invoice_data['subscription']}")
            return subscription
            
        except Subscription.DoesNotExist:
            logger.warning(f"Subscription not found: {invoice_data['subscription']}")
            return None
        except Exception as e:
            logger.error(f"Error handling payment failure: {str(e)}")
            raise
    
    @staticmethod
    def _handle_payment_succeeded(invoice_data):
        """
        Handle successful payment from Stripe
        
        Args:
            invoice_data: Stripe invoice object or invoice_payment object
            
        Returns:
            Subscription: The subscription with successful payment
        """
        try:
            # Handle different event types
            if 'subscription' in invoice_data:
                # Direct invoice object
                subscription_id = invoice_data['subscription']
            elif 'invoice' in invoice_data:
                # invoice_payment object - need to fetch the invoice
                invoice_id = invoice_data['invoice']
                invoice = stripe.Invoice.retrieve(invoice_id)
                subscription_id = invoice.get('subscription')
                if not subscription_id:
                    logger.warning(f"No subscription found in invoice: {invoice_id}")
                    return None
            else:
                logger.warning(f"No subscription or invoice field in payment data: {invoice_data}")
                return None
            
            subscription = Subscription.objects.get(
                stripe_subscription_id=subscription_id
            )
            
            # Reset usage counters on successful payment (monthly reset)
            if subscription.status == 'past_due':
                subscription.status = 'active'
                subscription.bandwidth_used_bytes = 0
                subscription.last_usage_reset = timezone.now()
                subscription.save()
            
            logger.info(f"Payment succeeded for subscription: {subscription_id}")
            return subscription
            
        except Subscription.DoesNotExist:
            logger.warning(f"Subscription not found: {subscription_id}")
            return None
        except Exception as e:
            logger.error(f"Error handling payment success: {str(e)}")
            raise
    
    @staticmethod
    def _sync_usage_from_dataroom(subscription):
        """
        Sync current usage from dataroom to subscription
        
        Args:
            subscription: Subscription object to update
        """
        try:
            business_profile = subscription.business_profile
            
            # Get current storage usage from dataroom
            if hasattr(business_profile, 'dataroom'):
                dataroom = business_profile.dataroom
                subscription.storage_used_bytes = dataroom.used_storage
            
            # Get current user count
            subscription.users_count = business_profile.user_profiles.filter(is_active=True).count()
            
            # Get current transaction count
            subscription.transactions_count = business_profile.transactions.filter(
                status__in=['ACTIVE', 'COMPLETED']
            ).count()
            
            subscription.save(update_fields=[
                'storage_used_bytes', 'users_count', 'transactions_count'
            ])
            
            logger.info(f"Synced usage for subscription: {subscription.id}")
            
        except Exception as e:
            logger.error(f"Error syncing usage from dataroom: {str(e)}")
            raise
    
    @staticmethod
    def get_customer_subscription(customer_id):
        """
        Get subscription for a Stripe customer
        
        Args:
            customer_id: Stripe customer ID
            
        Returns:
            Subscription: The subscription object or None
        """
        try:
            return Subscription.objects.get(stripe_customer_id=customer_id)
        except Subscription.DoesNotExist:
            return None
        except Exception as e:
            logger.error(f"Error getting customer subscription: {str(e)}")
            raise
