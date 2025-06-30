import threading
from core.models import Transaction

# Thread local storage to hold the current organization ID
_thread_locals = threading.local()

def get_current_organization_id():
    """
    Returns the current organization ID from thread local storage
    """
    return getattr(_thread_locals, 'current_organization_id', None)

class OrganizationMiddleware:
    """
    Middleware that sets organization info in thread local storage
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Clear any previous value
        if hasattr(_thread_locals, 'current_organization_id'):
            delattr(_thread_locals, 'current_organization_id')
            
        # Get active business profile from session
        if hasattr(request, 'user') and request.user.is_authenticated:
            print("Session contents:", dict(request.session))
            
            # First check if there's an active transaction ID
            active_transaction_id = request.session.get('active_transaction_id')
            if active_transaction_id:
                try:
                    transaction = Transaction.objects.select_related('startup').get(id=active_transaction_id)
                    current_organization_id = str(transaction.startup.id)
                    # Set organization based on transaction's startup
                    _thread_locals.current_organization_id = str(transaction.startup.id)
                    print(f"Set organization from transaction {active_transaction_id}: {transaction.startup.id}")
                except Transaction.DoesNotExist:
                    # If transaction doesn't exist, clear the session
                    request.session.pop('active_transaction_id', None)
                    request.session.save()
                    print(f"Transaction {active_transaction_id} not found, cleared from session")
                except Exception as e:
                    print(f"Error getting transaction {active_transaction_id}: {str(e)}")
            else:
                # Fall back to active business profile
                active_profile_id = request.session.get('active_business_profile_id')
                if active_profile_id:
                    try:
                        from core.models import UserBusinessProfile
                        active_business_profile = UserBusinessProfile.objects.get(
                            id=active_profile_id,
                            user=request.user
                        )
                        if active_business_profile.business_profile:
                            # Store the organization ID
                            _thread_locals.current_organization_id = str(active_business_profile.business_profile.id)
                            print(f"Set organization from business profile: {active_business_profile.business_profile.id}")
                    except UserBusinessProfile.DoesNotExist:
                        pass

        response = self.get_response(request)
        return response 