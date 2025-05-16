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