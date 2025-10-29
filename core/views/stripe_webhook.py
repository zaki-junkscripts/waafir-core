from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.conf import settings
from django.utils.decorators import method_decorator
from django.views import View
import stripe
import logging

logger = logging.getLogger(__name__)

@method_decorator(csrf_exempt, name='dispatch')
class StripeWebhookView(View):
    """
    Handle Stripe webhooks for subscription events
    This endpoint bypasses CSRF protection since Stripe doesn't send CSRF tokens
    """
    
    def post(self, request):
        payload = request.body
        sig_header = request.META.get('HTTP_STRIPE_SIGNATURE')
        
        if not sig_header:
            logger.error("Missing Stripe signature header")
            return JsonResponse({'error': 'Missing signature header'}, status=400)
        
        if not settings.STRIPE_WEBHOOK_SECRET:
            logger.error("STRIPE_WEBHOOK_SECRET not configured")
            return JsonResponse({'error': 'Webhook secret not configured'}, status=500)
        
        try:
            event = stripe.Webhook.construct_event(
                payload, sig_header, settings.STRIPE_WEBHOOK_SECRET
            )
            logger.info(f"Successfully verified webhook signature for event: {event['type']}")
        except ValueError as e:
            logger.error(f"Invalid payload in Stripe webhook: {str(e)}")
            return JsonResponse({'error': 'Invalid payload'}, status=400)
        except stripe.error.SignatureVerificationError as e:
            logger.error(f"Invalid signature in Stripe webhook: {str(e)}")
            return JsonResponse({'error': 'Invalid signature'}, status=400)
        
        try:
            from core.services.stripe_service import StripeService
            result = StripeService.handle_webhook(event)
            logger.info(f"Successfully processed webhook: {event['type']}")
            return JsonResponse({'status': 'success'})
        except Exception as e:
            logger.error(f"Webhook processing error: {str(e)}")
            return JsonResponse({'error': 'Webhook processing failed'}, status=500)

# Create the view instance
stripe_webhook = StripeWebhookView.as_view()
