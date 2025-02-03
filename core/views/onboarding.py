from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from ..models import BusinessProfile, KYC_AML
from datetime import datetime

def check_onboarding_access(view_func):
    """Decorator to check if user can access specific onboarding step"""
    def wrapper(request, *args, **kwargs):
        if request.user.is_onboarding_completed:
            return redirect('home')
        return view_func(request, *args, **kwargs)
    return wrapper

@login_required(login_url='login')
@check_onboarding_access
def choose_user_type(request):
    # Redirect if user has already completed this step
    if request.user.has_business_profile:
        return redirect(request.user.current_onboarding_url)
    
    if request.method == 'POST':
        user_type = request.POST.get('user_type')
        if user_type in [BusinessProfile.UserProfileType.INVESTOR.value, BusinessProfile.UserProfileType.STARTUP.value]:
            return redirect('onboarding_step_one', user_type=user_type)
        else:
            messages.error(request, 'Invalid user type selected.')
    
    return render(request, 'onboarding/choose_type.html')

@login_required(login_url='login')
@check_onboarding_access
def onboarding_step_one(request, user_type):
    # Redirect if user has already completed this step
    if request.user.has_business_profile:
        return redirect(request.user.current_onboarding_url)
    
    if request.method == 'POST':
        company_name = request.POST.get('company_name')
        address = request.POST.get('address')
        website = request.POST.get('website')
        business_segment = request.POST.get('business_segment')
        countries_operated = request.POST.get('countries_operated')
        team_size = request.POST.get('team_size')
        founded_date = request.POST.get('founded_date')
        current_stage = request.POST.get('current_stage')
        
        # Basic validation
        if not all([company_name, address, website, business_segment, countries_operated, team_size, founded_date, current_stage]):
            messages.error(request, 'All fields are required.')
            return render(request, 'onboarding/step_one.html', {'user_type': user_type})
        
        try:
            # Convert string date to datetime object
            founded_date = datetime.strptime(founded_date, '%Y-%m-%d').date()
            team_size = int(team_size)
            
            # Create business profile
            business_profile = BusinessProfile.objects.create(
                user=request.user,
                company_name=company_name,
                address=address,
                website=website,
                business_segment=business_segment,
                countries_operated=countries_operated,
                team_size=team_size,
                founded_date=founded_date,
                current_stage=current_stage,
                user_profile_type=user_type
            )
            
            return redirect('onboarding_step_two')
            
        except (ValueError, TypeError) as e:
            messages.error(request, 'Invalid data provided. Please check your inputs.')
            return render(request, 'onboarding/step_one.html', {'user_type': user_type})
    
    return render(request, 'onboarding/step_one.html', {'user_type': user_type})

@login_required(login_url='login')
@check_onboarding_access
def onboarding_step_two(request):
    # Ensure previous step is completed and this step isn't
    if not request.user.has_business_profile or request.user.nda_signed:
        return redirect(request.user.current_onboarding_url)
    
    if request.method == 'POST':
        # Handle NDA acceptance
        if request.POST.get('accept_nda') == 'true':
            request.user.nda_signed = True
            request.user.save()
            return redirect('onboarding_step_three')
        else:
            messages.error(request, 'You must accept the NDA to proceed.')
    
    return render(request, 'onboarding/step_two.html')

@login_required(login_url='login')
@check_onboarding_access
def onboarding_step_three(request):
    # Ensure previous steps are completed and this step isn't
    if not request.user.has_business_profile or not request.user.nda_signed or request.user.has_completed_kyc:
        return redirect(request.user.current_onboarding_url)
    
    if request.method == 'POST':
        # Get KYC/AML form data
        registration_country_id = request.POST.get('registration_country_id')
        registration_number = request.POST.get('registration_number')
        registration_address = request.POST.get('registration_address')
        group_structure_file = request.FILES.get('group_structure_file')
        shareholder_file = request.FILES.get('shareholder_file')
        
        # Basic validation
        if not all([registration_country_id, registration_number, registration_address, 
                   group_structure_file, shareholder_file]):
            messages.error(request, 'All fields are required.')
            return render(request, 'onboarding/step_three.html')
        
        try:
            # Get user's business profile
            business_profile = BusinessProfile.objects.get(user=request.user)
            
            # Create KYC/AML profile
            KYC_AML.objects.create(
                business_profile=business_profile,
                registration_country_id=registration_country_id,
                registration_number=registration_number,
                registration_address=registration_address,
                group_structure_file=group_structure_file,
                shareholder_file=shareholder_file
            )
            
            messages.success(request, 'Onboarding completed successfully!')
            return redirect('home')
            
        except Exception as e:
            messages.error(request, 'Error processing KYC/AML information. Please try again.')
            return render(request, 'onboarding/step_three.html')
    
    return render(request, 'onboarding/step_three.html') 