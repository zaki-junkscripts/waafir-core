from datetime import datetime
from .utils.theme import get_theme_context
from .models import UserBusinessProfile

def common_variables(request):
    context = {
        'year': datetime.now().year,
        **get_theme_context()
    }
    
    # Add active business profile to context if user is authenticated
    if request.user.is_authenticated:
        active_profile_id = request.session.get('active_business_profile_id')
        
        if active_profile_id:
            try:
                # Get the active business profile
                active_business_profile = UserBusinessProfile.objects.select_related(
                    'business_profile'
                ).get(
                    id=active_profile_id,
                    user=request.user
                )
                context['active_business_profile'] = active_business_profile
            except UserBusinessProfile.DoesNotExist:
                # Clear invalid session data
                if 'active_business_profile_id' in request.session:
                    del request.session['active_business_profile_id']
    
    return context 