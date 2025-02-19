from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from ..models import BusinessProfile, KYC_AML, Invoice, Shareholders, Dataroom
from datetime import datetime
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from ..utils.s3_utils import upload_file_to_s3
from ..utils.file_validators import FileValidators
import re

def get_friendly_file_error(field_name, error_message):
    """Convert technical file validation errors to user-friendly messages"""
    file_type_mappings = {
        'registration_certificate': 'PDF, JPG, JPEG, or PNG',
        'group_structure_file': 'PDF',
        'shareholder_file': 'PDF, DOC, DOCX, XLS, or XLSX',
        'shareholder_pictures': 'Image files (JPG, JPEG, PNG)',
        'shareholder_address_proofs': 'PDF, JPG, JPEG, or PNG'
    }
    
    if "File extension" in error_message:
        return f"Please upload a {file_type_mappings.get(field_name, 'valid')} file"
    elif "30MB" in error_message:
        return "File size must not exceed 30MB"
    return error_message

def check_onboarding_access(view_func):
    """Decorator to check if user can access specific onboarding step"""
    def wrapper(request, *args, **kwargs):
        if request.user.is_onboarding_completed:
            return redirect('home')
        return view_func(request, *args, **kwargs)
    return wrapper

@login_required(login_url='login')
@check_onboarding_access
def onboarding_step_one(request):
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
        user_type = request.POST.get('user_profile_type')
        
        # Basic validation
        if not all([company_name, address, website, business_segment, countries_operated, 
                   team_size, founded_date, current_stage, user_type]):
            messages.error(request, 'All fields are required.')
            return render(request, 'onboarding/step_one.html')
        
        # Validate user type
        valid_types = {
            BusinessProfile.UserProfileType.INVESTOR.value,
            BusinessProfile.UserProfileType.STARTUP.value
        }
        
        if user_type not in valid_types:
            messages.error(request, 'Invalid user type selected.')
            return render(request, 'onboarding/step_one.html')
        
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

            # Create dataroom for the business profile
            Dataroom.objects.create(
                name=f"{company_name}'s Dataroom",
                business_profile=business_profile
            )
            
            return redirect('onboarding_step_two')
            
        except (ValueError, TypeError) as e:
            messages.error(request, 'Invalid data provided. Please check your inputs.')
            return render(request, 'onboarding/step_one.html')
    
    context = {
        'valid_types': {
            'investor': BusinessProfile.UserProfileType.INVESTOR.value,
            'startup': BusinessProfile.UserProfileType.STARTUP.value
        }
    }
    return render(request, 'onboarding/step_one.html', context)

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
    
    # Initialize context with empty form data
    context = {
        'form_data': {},
        'errors': {}
    }
    
    if request.method == 'POST':
        # Store all form data in context for persistence
        context['form_data'] = {
            'registration_country_id': request.POST.get('registration_country_id', ''),
            'registration_number': request.POST.get('registration_number', ''),
            'registration_address': request.POST.get('registration_address', ''),
            'invoice_contact_name': request.POST.get('invoice_contact_name', ''),
            'invoice_contact_email': request.POST.get('invoice_contact_email', ''),
            'invoice_contact_phone': request.POST.get('invoice_contact_phone', ''),
            'shareholder_names': request.POST.getlist('shareholder_names[]'),
            'shareholder_phones': request.POST.getlist('shareholder_phones[]'),
        }
        
        # Validate required fields
        required_fields = {
            'registration_country_id': 'Registration Country',
            'registration_number': 'Registration Number',
            'registration_address': 'Registration Address',
            'invoice_contact_name': 'Invoice Contact Name',
            'invoice_contact_email': 'Invoice Contact Email',
            'invoice_contact_phone': 'Invoice Contact Phone'
        }
        
        # Check required text fields
        for field, label in required_fields.items():
            if not request.POST.get(field):
                context['errors'][field] = f'{label} is required'

        # Validate required files
        required_files = {
            'registration_certificate': 'Registration Certificate',
            'group_structure_file': 'Group Structure Document',
            'shareholder_file': 'Shareholder List'
        }
        
        # Store S3 URLs for uploaded files
        s3_urls = {}
        business_profile = BusinessProfile.objects.get(user=request.user)
        profile_type = business_profile.user_profile_type
        business_profile_id = str(business_profile.id)
        
        for field, label in required_files.items():
            if field not in request.FILES:
                context['errors'][field] = f'{label} is required'
            else:
                file = request.FILES[field]
                try:
                    # Get and run the validator for this field
                    validator = FileValidators.get_validator_for_field(field)
                    if validator:
                        validator(file)
                    
                    # Upload to S3 if validation passes
                    success, result = upload_file_to_s3(file, profile_type, business_profile_id, field)
                    if success:
                        s3_urls[field] = result
                    else:
                        context['errors'][field] = f'Failed to upload {label}: {result}'
                        
                except ValidationError as e:
                    context['errors'][field] = FileValidators.get_friendly_error_message(field, str(e))

        # Validate email format
        if request.POST.get('invoice_contact_email'):
            try:
                validate_email(request.POST.get('invoice_contact_email'))
            except ValidationError:
                context['errors']['invoice_contact_email'] = 'Please enter a valid email address'

        # Validate phone format
        phone_pattern = r'^\+?1?\d{9,15}$'
        if request.POST.get('invoice_contact_phone'):
            if not re.match(phone_pattern, request.POST.get('invoice_contact_phone')):
                context['errors']['invoice_contact_phone'] = 'Phone number must be in international format (e.g., +999999999)'

        # Validate shareholder data if provided
        shareholder_names = request.POST.getlist('shareholder_names[]')
        shareholder_phones = request.POST.getlist('shareholder_phones[]')
        shareholder_pictures = request.FILES.getlist('shareholder_pictures[]')
        shareholder_address_proofs = request.FILES.getlist('shareholder_address_proofs[]')

        # Store S3 URLs for shareholder files
        shareholder_picture_urls = []
        shareholder_proof_urls = []

        if any([shareholder_names, shareholder_phones, shareholder_pictures, shareholder_address_proofs]):
            if not (len(shareholder_names) == len(shareholder_phones) == len(shareholder_pictures) == len(shareholder_address_proofs)):
                context['errors']['shareholders'] = 'Please provide complete information for all shareholders'
            else:
                # Validate each shareholder's data
                for idx, (name, phone) in enumerate(zip(shareholder_names, shareholder_phones)):
                    if not name:
                        context['errors'][f'shareholder_name_{idx}'] = 'Shareholder name is required'
                    if not re.match(phone_pattern, phone):
                        context['errors'][f'shareholder_phone_{idx}'] = 'Invalid phone number format'
                
                # Validate and upload shareholder files
                for idx, (picture, proof) in enumerate(zip(shareholder_pictures, shareholder_address_proofs)):
                    try:
                        if picture:
                            # Validate picture
                            validator = FileValidators.get_validator_for_field('shareholder_picture')
                            if validator:
                                validator(picture)
                            success, result = upload_file_to_s3(picture, profile_type, business_profile_id, f'shareholder_picture_{idx}')
                            if success:
                                shareholder_picture_urls.append(result)
                            else:
                                context['errors'][f'shareholder_picture_{idx}'] = f'Failed to upload picture: {result}'
                    except ValidationError as e:
                        context['errors'][f'shareholder_picture_{idx}'] = FileValidators.get_friendly_error_message('shareholder_pictures', str(e))
                    
                    try:
                        if proof:
                            # Validate proof
                            validator = FileValidators.get_validator_for_field('shareholder_address_proof')
                            if validator:
                                validator(proof)
                            success, result = upload_file_to_s3(proof, profile_type, business_profile_id, f'shareholder_address_proof_{idx}')
                            if success:
                                shareholder_proof_urls.append(result)
                            else:
                                context['errors'][f'shareholder_address_proof_{idx}'] = f'Failed to upload proof: {result}'
                    except ValidationError as e:
                        context['errors'][f'shareholder_address_proof_{idx}'] = FileValidators.get_friendly_error_message('shareholder_address_proofs', str(e))

        # If there are no errors, proceed with saving
        if not context['errors']:
            try:
                # Create KYC/AML profile with S3 URLs
                kyc_profile = KYC_AML.objects.create(
                    business_profile=business_profile,
                    registration_country_id=request.POST['registration_country_id'],
                    registration_number=request.POST['registration_number'],
                    registration_address=request.POST['registration_address'],
                    registration_certificate=s3_urls['registration_certificate'],
                    group_structure_file=s3_urls['group_structure_file'],
                    shareholder_file=s3_urls['shareholder_file']
                )
                
                # Create Invoice Contact
                Invoice.objects.create(
                    kyc_id=kyc_profile,
                    contact_name=request.POST['invoice_contact_name'],
                    contact_email=request.POST['invoice_contact_email'],
                    contact_phone=request.POST['invoice_contact_phone']
                )
                
                # Create Shareholders records if provided
                for name, phone, picture_url, proof_url in zip(shareholder_names, shareholder_phones, shareholder_picture_urls, shareholder_proof_urls):
                    if name and phone and picture_url and proof_url:
                        Shareholders.objects.create(
                            kyc_id=kyc_profile,
                            shareholder_name=name,
                            shareholder_phone=phone,
                            shareholder_picture=picture_url,
                            shareholder_email='placeholder@email.com',  # This should be collected in the form
                            shareholder_address_proof=proof_url
                        )
                
                messages.success(request, 'KYC/AML information submitted successfully!')
                return redirect('home')
                
            except Exception as e:
                messages.error(request, f'An error occurred while saving your information: {str(e)}')
        else:
            # Add error message for form validation failures
            messages.error(request, 'Please correct the errors below and try again.')
    
    return render(request, 'onboarding/step_three.html', context) 