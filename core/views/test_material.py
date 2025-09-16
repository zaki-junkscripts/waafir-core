from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from ..models import UserBusinessProfile

@login_required(login_url='login')
def test_material_dashboard(request):
    """
    Test view for the new Material UI dashboard layout
    """
    # Get user's business profiles for organization dropdown
    user_business_profiles = UserBusinessProfile.objects.filter(
        user=request.user
    ).select_related('business_profile').order_by('business_profile__company_name')
    
    # Build organization options from user's business profiles
    organization_options = []
    current_organization = None
    
    for profile in user_business_profiles:
        organization_options.append({
            'value': str(profile.id),
            'text': profile.business_profile.company_name,
            'description': profile.business_profile.get_user_profile_type_display()
        })
    
    # Get active business profile from session or use first available
    active_profile_id = request.session.get('active_business_profile_id')
    active_business_profile = None
    
    if active_profile_id:
        try:
            active_business_profile = UserBusinessProfile.objects.select_related(
                'business_profile'
            ).get(id=active_profile_id, user=request.user)
            current_organization = str(active_business_profile.id)
        except UserBusinessProfile.DoesNotExist:
            # Clear invalid session data
            if 'active_business_profile_id' in request.session:
                del request.session['active_business_profile_id']
    
    # Fallback to first profile if no active profile is set
    if not active_business_profile and user_business_profiles.exists():
        active_business_profile = user_business_profiles.first()
        current_organization = str(active_business_profile.id)
        # Set this as the active profile in session
        request.session['active_business_profile_id'] = str(active_business_profile.id)
        request.session.save()
    
    # Sample data for dropdown components (keeping for testing other dropdowns)
    business_options = [
        {'value': 'hive_club', 'text': 'Hive Club'},
        {'value': 'test_business_1', 'text': 'Test Business 1'},
        {'value': 'test_business_2', 'text': 'Test Business 2'},
        {'value': 'test_business_3', 'text': 'Test Business 3'},
    ]
    
    user_options = [
        {'value': 'alexa_smith', 'text': 'Alexa Smith', 'description': 'Admin', 'icon': 'person'},
        {'value': 'john_doe', 'text': 'John Doe', 'description': 'Manager', 'icon': 'person'},
        {'value': 'jane_wilson', 'text': 'Jane Wilson', 'description': 'User', 'icon': 'person'},
        {'value': 'mike_johnson', 'text': 'Mike Johnson', 'description': 'Viewer', 'icon': 'person'},
        {'value': 'sarah_brown', 'text': 'Sarah Brown', 'description': 'Editor', 'icon': 'person'},
    ]
    
    doc_options = [
        {'value': 'pdf', 'text': 'PDF Document', 'icon': 'picture_as_pdf', 'description': 'Portable Document Format'},
        {'value': 'docx', 'text': 'Word Document', 'icon': 'description', 'description': 'Microsoft Word Document'},
        {'value': 'xlsx', 'text': 'Excel Spreadsheet', 'icon': 'table_chart', 'description': 'Microsoft Excel Spreadsheet'},
        {'value': 'pptx', 'text': 'PowerPoint Presentation', 'icon': 'slideshow', 'description': 'Microsoft PowerPoint Presentation'},
        {'value': 'image', 'text': 'Image File', 'icon': 'image', 'description': 'Image files (JPG, PNG, GIF)'},
    ]
    
    context = {
        'user': request.user,
        'active_business_profile': active_business_profile,
        'business_options': business_options,
        'user_options': user_options,
        'doc_options': doc_options,
        'organization_options': organization_options,
        'current_organization': current_organization,
    }
    return render(request, 'dashboard_material.html', context)


