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
    
    # Dummy user data for testing the users table
    dummy_users = [
        {
            'id': 1,
            'first_name': 'Alexa',
            'last_name': 'Smith',
            'email': 'alexa.smith@example.com',
            'profile_picture': None,
            'is_active': True,
            'nda_signed': True,
            'nda_signed_date': '2024-01-15',
            'role': 'owner',
            'get_full_name': 'Alexa Smith',
            'get_role_display': 'Owner',
            'get_nda_status_display': 'Signed'
        },
        {
            'id': 2,
            'first_name': 'John',
            'last_name': 'Doe',
            'email': 'john.doe@example.com',
            'profile_picture': None,
            'is_active': True,
            'nda_signed': True,
            'nda_signed_date': '2024-01-20',
            'role': 'admin',
            'get_full_name': 'John Doe',
            'get_role_display': 'Admin',
            'get_nda_status_display': 'Signed'
        },
        {
            'id': 3,
            'first_name': 'Jane',
            'last_name': 'Wilson',
            'email': 'jane.wilson@example.com',
            'profile_picture': None,
            'is_active': True,
            'nda_signed': False,
            'nda_signed_date': None,
            'role': 'editor',
            'get_full_name': 'Jane Wilson',
            'get_role_display': 'Editor',
            'get_nda_status_display': 'Not Signed'
        },
        {
            'id': 4,
            'first_name': 'Mike',
            'last_name': 'Johnson',
            'email': 'mike.johnson@example.com',
            'profile_picture': None,
            'is_active': False,
            'nda_signed': False,
            'nda_signed_date': None,
            'role': 'viewer',
            'get_full_name': 'Mike Johnson',
            'get_role_display': 'Viewer',
            'get_nda_status_display': 'Not Signed'
        },
        {
            'id': 5,
            'first_name': 'Sarah',
            'last_name': 'Brown',
            'email': 'sarah.brown@example.com',
            'profile_picture': None,
            'is_active': True,
            'nda_signed': True,
            'nda_signed_date': '2024-02-01',
            'role': 'editor',
            'get_full_name': 'Sarah Brown',
            'get_role_display': 'Editor',
            'get_nda_status_display': 'Signed'
        },
        {
            'id': 6,
            'first_name': 'David',
            'last_name': 'Lee',
            'email': 'david.lee@example.com',
            'profile_picture': None,
            'is_active': True,
            'nda_signed': False,
            'nda_signed_date': None,
            'role': 'viewer',
            'get_full_name': 'David Lee',
            'get_role_display': 'Viewer',
            'get_nda_status_display': 'Pending'
        },
        {
            'id': 7,
            'first_name': 'Emily',
            'last_name': 'Davis',
            'email': 'emily.davis@example.com',
            'profile_picture': None,
            'is_active': True,
            'nda_signed': True,
            'nda_signed_date': '2024-01-25',
            'role': 'admin',
            'get_full_name': 'Emily Davis',
            'get_role_display': 'Admin',
            'get_nda_status_display': 'Signed'
        },
        {
            'id': 8,
            'first_name': 'Robert',
            'last_name': 'Taylor',
            'email': 'robert.taylor@example.com',
            'profile_picture': None,
            'is_active': False,
            'nda_signed': True,
            'nda_signed_date': '2024-01-10',
            'role': 'viewer',
            'get_full_name': 'Robert Taylor',
            'get_role_display': 'Viewer',
            'get_nda_status_display': 'Signed'
        }
    ]

    context = {
        'user': request.user,
        'active_business_profile': active_business_profile,
        'business_options': business_options,
        'user_options': user_options,
        'doc_options': doc_options,
        'organization_options': organization_options,
        'current_organization': current_organization,
        'users': dummy_users,
    }
    return render(request, 'dashboard_material.html', context)


