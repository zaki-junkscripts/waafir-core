from datetime import datetime
from .utils.theme import get_theme_context, ThemeColors
from .models import UserBusinessProfile
from django.conf import settings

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
            except (UserBusinessProfile.DoesNotExist, ValueError, TypeError) as e:
                # Clear invalid session data
                if 'active_business_profile_id' in request.session:
                    del request.session['active_business_profile_id']
    
    return context 

def check_user_permissions(request):
    """
    Context processor to check if the current user is a startup owner.
    This makes the 'is_startup_owner' variable available in all templates.
    """
    context = {
        'is_startup_owner': False,
        'debug': settings.DEBUG,
    }
    
    # Check if user is authenticated
    if not request.user.is_authenticated:
        return context
    
    # Check if user is a startup owner for any business
    try:
        is_owner = UserBusinessProfile.objects.filter(
            user=request.user,
            role=UserBusinessProfile.UserRole.OWNER
        ).exists()
        context['is_startup_owner'] = is_owner
    except Exception:
        # If any error occurs, default to False
        context['is_startup_owner'] = False
    
    return context 

def common_context(request):
    context = {
        'theme_colors': {
            # Brand Colors
            'primary': ThemeColors.PRIMARY,
            'primary_light': ThemeColors.PRIMARY_LIGHT,
            'primary_dark': ThemeColors.PRIMARY_DARK,
            'accent': ThemeColors.ACCENT,
            'accent_light': ThemeColors.ACCENT_LIGHT,
            'accent_dark': ThemeColors.ACCENT_DARK,
            
            # Neutral Colors
            'gray_text': ThemeColors.GRAY_TEXT,
            'gray_light': ThemeColors.GRAY_LIGHT,
            'gray_lighter': ThemeColors.GRAY_LIGHTER,
            'white': ThemeColors.WHITE,
            'border': ThemeColors.BORDER,
            'background': ThemeColors.BACKGROUND,
        }
    }
    
    # Add profile completion percentage for authenticated users
    if request.user.is_authenticated:
        try:
            context['profile_completion_percentage'] = request.user.profile_completion_percentage
        except (AttributeError, Exception) as e:
            context['profile_completion_percentage'] = 0
    
    return context 

def organization_context(request):
    """
    Context processor to provide organization switcher data globally.
    This makes organization_options and current_organization available in all templates.
    """
    context = {
        'organization_options': [],
        'current_organization': None,
    }
    
    # Only add organization data for authenticated users
    if not request.user.is_authenticated:
        return context
    
    try:
        # Get all business profiles the user belongs to
        user_business_profiles_for_switcher = UserBusinessProfile.objects.filter(
            user=request.user
        ).select_related('business_profile').order_by('business_profile__company_name')
        
        # Create organization options for dropdown
        organization_options = []
        for profile in user_business_profiles_for_switcher:
            # Get organization type display name
            org_type = profile.business_profile.user_profile_type
            org_type_display = 'Investor' if org_type == 'investor' else 'Startup'
            
            organization_options.append({
                'value': str(profile.id),
                'text': profile.business_profile.company_name,
                'type': org_type_display
            })
        
        # Get current organization (active profile)
        active_profile_id = request.session.get('active_business_profile_id')
        current_organization = str(active_profile_id) if active_profile_id else None
        
        context['organization_options'] = organization_options
        context['current_organization'] = current_organization
        
    except Exception as e:
        # If any error occurs, return empty context
        # This prevents the organization switcher from breaking the entire page
        pass
    
    return context