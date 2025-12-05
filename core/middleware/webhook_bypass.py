"""
Middleware to bypass certain middleware processing for webhook endpoints.
Webhooks from external services (like Stripe) need to bypass authentication,
CSRF, and other middleware that would interfere with their processing.
"""


class WebhookBypassMiddleware:
    """
    Middleware that marks webhook requests so other middleware can skip processing.
    This middleware runs early in the stack to set flags before other middleware execute.
    """
    
    def __init__(self, get_response):
        self.get_response = get_response
        # Webhook paths that should bypass middleware
        self.webhook_paths = [
            '/api/stripe/webhook',
        ]

    def __call__(self, request):
        # Check if this is a webhook request
        path = request.path
        is_webhook = any(path.startswith(webhook_path) for webhook_path in self.webhook_paths)
        
        # Mark the request so other middleware can check this flag
        request.is_webhook = is_webhook
        
        # Continue with the response
        return self.get_response(request)
