import logging
from ..models import UserBusinessProfile

def get_business_profile_for_user(request):
    """
    Get the business profile for the current user from the request.
    Returns the UserBusinessProfile object, not the BusinessProfile itself.
    """
    try:
        if not request.user.is_authenticated:
            logging.info("User is not authenticated, returning None")
            return None
            
        # Check if there's an active profile in the session
        active_profile_id = request.session.get('active_business_profile_id')
        if active_profile_id:
            logging.info(f"Found active_business_profile_id in session: {active_profile_id}")
            active_profile = UserBusinessProfile.objects.filter(
                id=active_profile_id,
                user=request.user
            ).first()
            
            if active_profile:
                logging.info(f"Retrieved UserBusinessProfile from session id: {active_profile.id}, company: {active_profile.business_profile.company_name}")
                return active_profile
            else:
                logging.warning(f"No UserBusinessProfile found for session id: {active_profile_id}")
                
        # Fallback to first profile 
        active_profile = UserBusinessProfile.objects.filter(
            user=request.user
        ).first()
        
        if active_profile:
            logging.info(f"Falling back to first UserBusinessProfile: {active_profile.id}, company: {active_profile.business_profile.company_name}")
        else:
            logging.warning(f"No UserBusinessProfile found for user: {request.user.id}")
            
        return active_profile
    except Exception as e:
        logging.error(f"Error getting business profile for user: {e}")
        return None

def get_active_business_profile(request):
    """
    Get the active business profile exactly the same way as the context processor.
    This ensures consistency across the application.
    
    Returns the UserBusinessProfile object or None.
    """
    try:
        if not request.user.is_authenticated:
            return None
            
        active_profile_id = request.session.get('active_business_profile_id')
        
        if active_profile_id:
            try:
                # Get the active business profile (same as context processor)
                active_business_profile = UserBusinessProfile.objects.select_related(
                    'business_profile'
                ).get(
                    id=active_profile_id,
                    user=request.user
                )
                logging.info(f"Found active business profile: {active_business_profile.business_profile.company_name}")
                return active_business_profile
            except (UserBusinessProfile.DoesNotExist, ValueError, TypeError) as e:
                logging.warning(f"Invalid active_business_profile_id in session: {active_profile_id}, error: {e}")
                # Clear invalid session data (same as context processor)
                if 'active_business_profile_id' in request.session:
                    del request.session['active_business_profile_id']
        
        # If no active profile in session, fall back to the user's first profile
        fallback = UserBusinessProfile.objects.select_related('business_profile').filter(
            user=request.user
        ).first()
        if fallback:
            logging.info("No active profile in session; falling back to first UserBusinessProfile")
        return fallback
        
    except Exception as e:
        logging.error(f"Error getting active business profile: {e}")
        return None 