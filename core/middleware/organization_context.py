import threading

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
                        _thread_locals.current_organization_id = active_business_profile.business_profile.id
                except UserBusinessProfile.DoesNotExist:
                    pass

        response = self.get_response(request)
        return response 