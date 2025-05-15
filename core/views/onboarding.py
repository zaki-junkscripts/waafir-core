from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from ..models import BusinessProfile, KYC_AML, Invoice, Shareholders, Dataroom, DocumentAccess, UserBusinessProfile
from datetime import datetime
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from ..utils.s3_utils import upload_file_to_s3, generate_presigned_upload_url, get_presigned_document_url
from ..utils.file_validators import FileValidators
import re
import logging
from django.db import transaction
from django.urls import reverse
from django.http import HttpResponseBadRequest, JsonResponse
from core.models import CompanyInvitation
from django.utils import timezone
import boto3
from django.conf import settings
import json
import uuid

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
    logger = logging.getLogger(__name__)
    
    # Redirect if user has already completed this step
    if request.user.has_business_profile:
        logger.info(f"User {request.user.email} already has business profile, redirecting to {request.user.current_onboarding_url}")
        return redirect(request.user.current_onboarding_url)
    
    if request.method == 'POST':
        logger.info("Processing step one form submission")
        company_name = request.POST.get('company_name')
        address = request.POST.get('address')
        website = request.POST.get('website')
        business_segment = request.POST.get('business_segment')
        countries_operated = request.POST.get('countries_operated')
        team_size = request.POST.get('team_size')
        founded_date = request.POST.get('founded_date')
        user_type = request.POST.get('user_profile_type')
        
        logger.info(f"Form data received: company_name={company_name}, address={address}, website={website}, "
                   f"business_segment={business_segment}, countries_operated={countries_operated}, "
                   f"team_size={team_size}, founded_date={founded_date}, "
                   f"user_type={user_type}")
        
        # Basic validation
        if not all([company_name, address, website, business_segment, countries_operated, 
                   team_size, founded_date, user_type]):
            logger.warning("Missing required fields")
            messages.error(request, 'All fields are required.')
            return render(request, 'onboarding/step_one.html')
        
        # Validate user type
        valid_types = {
            BusinessProfile.UserProfileType.INVESTOR.value,
            BusinessProfile.UserProfileType.STARTUP.value
        }
        
        logger.info(f"Valid user types: {valid_types}")
        if user_type not in valid_types:
            logger.warning(f"Invalid user type: {user_type}")
            messages.error(request, 'Invalid user type selected.')
            return render(request, 'onboarding/step_one.html')
        
        try:
            # Convert string date to datetime object
            founded_date = datetime.strptime(founded_date, '%Y-%m-%d').date()
            team_size = int(team_size)
            
            # Validate founded date is not in the future
            today = datetime.now().date()
            if founded_date > today:
                logger.warning(f"Future founded date selected: {founded_date}")
                messages.error(request, 'Founded date cannot be in the future.')
                return render(request, 'onboarding/step_one.html')
            
            logger.info("Creating business profile")
            # Create business profile
            business_profile = BusinessProfile.objects.create(
                owner=request.user,  # Only use owner, not user
                company_name=company_name,
                address=address,
                website=website,
                business_segment=business_segment,
                countries_operated=countries_operated,
                team_size=team_size,
                founded_date=founded_date,
                user_profile_type=user_type
            )

            logger.info(f"Business profile created with ID: {business_profile.id}")

            # Create UserBusinessProfile for owner
            UserBusinessProfile.objects.create(
                user=request.user,
                business_profile=business_profile,
                role=UserBusinessProfile.UserRole.OWNER
            )
            logger.info("Created UserBusinessProfile with owner role")

            # Create dataroom for the business profile
            dataroom = Dataroom.objects.create(
                name=f"{company_name}'s Dataroom",
                business_profile=business_profile
            )
            logger.info(f"Dataroom created with ID: {dataroom.id}")
            
            logger.info("Redirecting to step two")
            return redirect('onboarding_step_two')
            
        except (ValueError, TypeError) as e:
            logger.error(f"Error creating business profile - ValueError/TypeError: {str(e)}")
            messages.error(request, 'Invalid data provided. Please check your inputs.')
            return render(request, 'onboarding/step_one.html')
        except Exception as e:
            logger.error(f"Unexpected error creating business profile: {str(e)}", exc_info=True)
            messages.error(request, 'An unexpected error occurred. Please try again.')
            return render(request, 'onboarding/step_one.html')
    
    context = {
        'valid_types': {
            'investor': BusinessProfile.UserProfileType.INVESTOR.value,
            'startup': BusinessProfile.UserProfileType.STARTUP.value
        }
    }
    return render(request, 'onboarding/step_one.html', context)

@login_required
def onboarding_step_two(request):
    logger = logging.getLogger(__name__)
    
    # If user has already signed NDA, redirect appropriately
    if request.user.nda_signed:
        # If user is joining a company, redirect back to join process
        if request.session.get('pending_company_join'):
            logger.info(f"User {request.user.email} has signed NDA, redirecting to join company")
            request.session['pending_company_join'] = False  # Clear the pending flag
            return redirect('join_company')
        # For regular users, continue to KYC/AML
        return redirect('onboarding_step_three')
    
    if request.method == 'POST':
        logger.info(f"Processing NDA acceptance for user {request.user.email}")
        accept_nda = request.POST.get('accept_nda') == 'true'
        
        if accept_nda:
            logger.info(f"User {request.user.email} accepted Terms of Use")
            request.user.nda_signed = True
            request.user.save()
            
            # If user is joining a company, redirect back to join process
            if request.session.get('pending_company_join'):
                logger.info(f"User {request.user.email} accepted Terms of Use, redirecting to join company")
                request.session['pending_company_join'] = False  # Clear the pending flag
                return redirect('join_company')
            
            # For regular users, continue to KYC/AML
            logger.info(f"User {request.user.email} proceeding to step three")
            return redirect('onboarding_step_three')
        else:
            logger.warning(f"User {request.user.email} did not accept Terms of Use")
            messages.error(request, 'You must accept the Terms of Use to continue.')
    
    # Get company name from business profile if available
    company_name = None
    if request.user.has_business_profile:
        user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
        if user_business_profile and user_business_profile.business_profile:
            company_name = user_business_profile.business_profile.company_name
    elif request.session.get('invitation_info'):
        company_name = request.session['invitation_info'].get('company_name')
    
    return render(request, 'onboarding/step_two.html', {'company_name': company_name})

@login_required(login_url='login')
def onboarding_step_three(request):
    # Only ensure previous steps are completed, but don't require KYC to not be completed yet
    if not request.user.has_business_profile or not request.user.nda_signed:
        return redirect(request.user.current_onboarding_url)
    
    # Initialize context with empty form data
    context = {
        'form_data': {},
        'errors': {}
    }
    
    # Get the business profile using owner field instead of user
    try:
        business_profile = BusinessProfile.objects.get(owner=request.user)
    except BusinessProfile.DoesNotExist:
        messages.error(request, 'Business profile not found.')
        return redirect('onboarding_step_one')
    
    # Check if this is for updating an existing KYC/AML profile
    is_update = request.user.has_completed_kyc
    if is_update:
        context['is_update'] = True
        
        # Fetch existing KYC data and pre-fill form
        try:
            kyc_profile = KYC_AML.objects.filter(business_profile=business_profile).first()
            if kyc_profile:
                # Get invoice contact info
                invoice = Invoice.objects.filter(kyc_id=kyc_profile).first()
                
                # Get shareholders
                shareholders = Shareholders.objects.filter(kyc_id=kyc_profile).all()
                
                # Pre-fill form data
                context['form_data'] = {
                    'registration_country_id': kyc_profile.registration_country_id,
                    'registration_number': kyc_profile.registration_number,
                    'registration_address': kyc_profile.registration_address,
                    'existing_registration_certificate': kyc_profile.registration_certificate,
                    'existing_group_structure_file': kyc_profile.group_structure_file,
                    'existing_shareholder_file': kyc_profile.shareholder_file,
                    # Add pre-signed preview URLs for KYCAML main files
                    'registration_certificate_preview_url': get_presigned_document_url(kyc_profile.registration_certificate) if kyc_profile.registration_certificate else '',
                    'group_structure_file_preview_url': get_presigned_document_url(kyc_profile.group_structure_file) if kyc_profile.group_structure_file else '',
                    'shareholder_file_preview_url': get_presigned_document_url(kyc_profile.shareholder_file) if kyc_profile.shareholder_file else '',
                }
                
                # Add invoice contact information if available
                if invoice:
                    context['form_data'].update({
                        'invoice_contact_name': invoice.contact_name,
                        'invoice_contact_email': invoice.contact_email,
                        'invoice_contact_phone': invoice.contact_phone,
                    })
                
                # Add shareholder information if available
                if shareholders:
                    shareholder_names = []
                    shareholder_phones = []
                    shareholder_pictures = []
                    shareholder_address_proofs = []
                    
                    for shareholder in shareholders:
                        shareholder_names.append(shareholder.shareholder_name)
                        shareholder_phones.append(shareholder.shareholder_phone)
                        shareholder_pictures.append(shareholder.shareholder_picture)
                        shareholder_address_proofs.append(shareholder.shareholder_address_proof)
                    
                    context['form_data'].update({
                        'shareholder_names': shareholder_names,
                        'shareholder_phones': shareholder_phones,
                        'existing_shareholder_pictures': shareholder_pictures,
                        'existing_shareholder_address_proofs': shareholder_address_proofs,
                    })
                    
                    # Add existing shareholders to context for the template
                    context['existing_shareholders'] = shareholders
        except Exception as e:
            logger.error(f"Error fetching existing KYC data: {str(e)}")
    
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
        profile_type = business_profile.user_profile_type
        business_profile_id = str(business_profile.id)

        # If updating, use existing file URLs if no new files uploaded
        if is_update:
            kyc_profile = KYC_AML.objects.filter(business_profile=business_profile).first()
            if kyc_profile:
                existing_files = {
                    'registration_certificate': kyc_profile.registration_certificate,
                    'group_structure_file': kyc_profile.group_structure_file,
                    'shareholder_file': kyc_profile.shareholder_file
                }
        
        for field, label in required_files.items():
            if field not in request.FILES:
                # If updating and no new file uploaded, use existing file URL
                if is_update and kyc_profile and existing_files[field]:
                    s3_urls[field] = existing_files[field]
                else:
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
                if is_update:
                    # Update existing KYC profile
                    kyc_profile = KYC_AML.objects.get(business_profile=business_profile)
                    kyc_profile.registration_country_id = request.POST['registration_country_id']
                    kyc_profile.registration_number = request.POST['registration_number']
                    kyc_profile.registration_address = request.POST['registration_address']
                    
                    # Update files only if new ones were uploaded
                    if 'registration_certificate' in s3_urls:
                        kyc_profile.registration_certificate = s3_urls['registration_certificate']
                    if 'group_structure_file' in s3_urls:
                        kyc_profile.group_structure_file = s3_urls['group_structure_file']
                    if 'shareholder_file' in s3_urls:
                        kyc_profile.shareholder_file = s3_urls['shareholder_file']
                    
                    kyc_profile.save()
                    
                    # Update invoice contact
                    invoice = Invoice.objects.filter(kyc_id=kyc_profile).first()
                    if invoice:
                        invoice.contact_name = request.POST['invoice_contact_name']
                        invoice.contact_email = request.POST['invoice_contact_email']
                        invoice.contact_phone = request.POST['invoice_contact_phone']
                        invoice.save()
                    
                    # For shareholders, delete existing ones and create new ones
                    Shareholders.objects.filter(kyc_id=kyc_profile).delete()
                else:
                    # Create new KYC/AML profile with S3 URLs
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
                
                # Create Shareholders records if provided (for both new and update)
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
                if is_update:
                    return redirect('profile_view')
                else:
                    return redirect('home')
                
            except Exception as e:
                messages.error(request, f'An error occurred while saving your information: {str(e)}')
        else:
            # Add error message for form validation failures
            messages.error(request, 'Please correct the errors below and try again.')
    
    return render(request, 'onboarding/step_three.html', context)

def company_choice_view(request):
    """View for choosing between joining an existing company or creating a new one"""
    logger = logging.getLogger(__name__)
    logger.info("Entering company_choice_view")
    
    # If no invitation info in session, redirect to regular onboarding
    invitation_info = request.session.get('invitation_info')
    logger.info(f"Invitation info from session: {invitation_info}")
    
    if not invitation_info:
        logger.warning("No invitation info found in session")
        messages.error(request, "No valid invitation found.")
        return redirect('onboarding_step_one')

    # Check if the invitation is valid
    try:
        logger.info(f"Checking invitation with token: {invitation_info.get('token')}")
        access = DocumentAccess.objects.filter(
            invitation_token=invitation_info['token'],
            email=request.user.email,
            invitation_accepted=False
        ).select_related('document__owner', 'granted_by').first()
        
        if not access:
            logger.warning(f"No valid access found for token {invitation_info['token']} and email {request.user.email}")
            messages.error(request, "Invalid or expired invitation.")
            if 'invitation_info' in request.session:
                del request.session['invitation_info']
            return redirect('onboarding_step_one')
            
        # Get business profile
        business_profile = BusinessProfile.objects.filter(
            owner_id=access.document.owner_id
        ).first()
        
        if not business_profile:
            logger.error(f"No business profile found for owner ID {access.document.owner_id}")
            messages.error(request, "Company profile not found.")
            if 'invitation_info' in request.session:
                del request.session['invitation_info']
            return redirect('onboarding_step_one')
            
        # Update the invitation info with company details
        invitation_info.update({
            'company_name': business_profile.company_name,
            'invited_by': access.granted_by.get_full_name() or access.granted_by.email
        })
        request.session['invitation_info'] = invitation_info
        logger.info(f"Successfully validated invitation for company {business_profile.company_name}")
        
    except Exception as e:
        logger.error(f"Error in company choice view: {str(e)}", exc_info=True)
        messages.error(request, "Invalid invitation. Please request a new one.")
        if 'invitation_info' in request.session:
            del request.session['invitation_info']
        return redirect('onboarding_step_one')

    logger.info("Rendering company choice template")
    return render(request, 'onboarding/company_choice.html', {
        'invitation_info': invitation_info
    })

def join_company_view(request):
    """Handle the process of joining an existing company"""
    logger = logging.getLogger(__name__)
    
    if request.method != 'POST':
        return redirect('company_choice')

    invitation_info = request.session.get('invitation_info')
    if not invitation_info:
        logger.error("No invitation info found in session")
        messages.error(request, 'Invalid invitation information')
        return redirect('onboarding_step_one')

    try:
        with transaction.atomic():
            logger.info(f"Processing invitation with token: {invitation_info.get('token')}")
            
            # Get the access permission
            access = DocumentAccess.objects.filter(
                invitation_token=invitation_info['token'],
                email=request.user.email,
                invitation_accepted=False
            ).select_related(
                'document',
                'document__owner'
            ).prefetch_related(
                'document__owner__user_business_profiles',
                'document__owner__user_business_profiles__business_profile'
            ).first()

            if not access:
                # Check if invitation was already accepted
                already_accepted = DocumentAccess.objects.filter(
                    invitation_token=invitation_info['token'],
                    email=request.user.email,
                    invitation_accepted=True
                ).exists()
                
                if already_accepted:
                    logger.error(f"Invitation already accepted for token {invitation_info['token']} and email {request.user.email}")
                    messages.error(request, 'This invitation has already been accepted.')
                else:
                    logger.error(f"No access found for token {invitation_info['token']} and email {request.user.email}")
                    messages.error(request, 'Invalid or expired invitation')
                return redirect('company_choice')

            # Get the business profile
            if not hasattr(access.document, 'owner') or not access.document.owner:
                logger.error(f"Document owner not found for access {access.id}")
                messages.error(request, 'Invalid document ownership information')
                return redirect('company_choice')

            user_business_profile = access.document.owner.user_business_profiles.select_related('business_profile').first()
            if not user_business_profile or not user_business_profile.business_profile:
                logger.error(f"No business profile found for document owner {access.document.owner_id}")
                messages.error(request, 'Company profile not found')
                return redirect('company_choice')

            business_profile = user_business_profile.business_profile

            # Check if user is already a member
            already_member = UserBusinessProfile.objects.filter(
                user=request.user,
                business_profile=business_profile
            ).exists()
            
            if already_member:
                logger.info(f"User {request.user.email} is already a member of company {business_profile.company_name}")
                # Clean up session data
                if 'invitation_info' in request.session:
                    del request.session['invitation_info']
                if 'pending_company_join' in request.session:
                    del request.session['pending_company_join']
                messages.info(request, f"You are already a member of {business_profile.company_name}")
                return redirect('home')

            # Mark NDA as signed for invited users
            request.user.nda_signed = True
            request.user.save()
            logger.info(f"Marked NDA as signed for invited user {request.user.email}")

            # Update all access permissions for this email
            DocumentAccess.objects.filter(
                email=request.user.email,
                invitation_accepted=False
            ).update(
                access_granted_user=request.user,
                invitation_accepted=True
            )

            try:
                # Create UserBusinessProfile
                UserBusinessProfile.objects.create(
                    user=request.user,
                    business_profile=business_profile,
                    role=UserBusinessProfile.UserRole.VIEWER
                )
                logger.info(f"Added user {request.user.email} as viewer to business profile {business_profile.id}")
            except Exception as e:
                logger.warning(f"Failed to create UserBusinessProfile: {str(e)}")
                # If it fails due to duplicate, just proceed
                if "duplicate key value" not in str(e):
                    raise

            # Mark onboarding as completed for invited users
            request.user.is_onboarding_completed = True
            request.user.save()
            logger.info(f"Marked onboarding as completed for invited user {request.user.email}")

            # Clean up session data
            if 'invitation_info' in request.session:
                del request.session['invitation_info']
            if 'pending_company_join' in request.session:
                del request.session['pending_company_join']

            messages.success(request, f'Welcome to {business_profile.company_name}! You now have access to shared documents.')
            return redirect('home')

    except Exception as e:
        logger.error(f"Error joining company: {str(e)}", exc_info=True)
        messages.error(request, 'Failed to join company. Please try again.')
        return redirect('company_choice')

@login_required
def join_company_with_nda(request):
    """Handle joining a company after accepting the NDA"""
    logger = logging.getLogger(__name__)
    
    if request.method != 'POST':
        return HttpResponseBadRequest("Invalid request method")

    invitation_token = request.POST.get('invitation_token')
    accept_nda = request.POST.get('accept_nda') == 'true'

    if not invitation_token:
        messages.error(request, "Invalid invitation token")
        return redirect('company_choice')

    if not accept_nda:
        messages.error(request, "You must accept the Terms of Use to join the company")
        return redirect('company_choice')

    try:
        # Get and validate invitation
        access = DocumentAccess.objects.filter(
            invitation_token=invitation_token,
            email=request.user.email,
            invitation_accepted=False
        ).select_related('document__owner').first()

        if not access:
            # Check if user has already joined
            already_member = UserBusinessProfile.objects.filter(
                user=request.user,
                business_profile__owner=access.document.owner if access else None
            ).exists()
            
            if already_member:
                logger.info(f"User {request.user.email} is already a member of the company")
                # Clean up session data
                if 'invitation_info' in request.session:
                    del request.session['invitation_info']
                if 'pending_company_join' in request.session:
                    del request.session['pending_company_join']
                messages.info(request, "You are already a member of this company")
                return redirect('home')
            else:
                messages.error(request, "Invalid or expired invitation")
                return redirect('company_choice')

        # Get business profile
        business_profile = BusinessProfile.objects.filter(
            owner_id=access.document.owner_id
        ).first()

        if not business_profile:
            messages.error(request, "Company profile not found")
            return redirect('company_choice')

        # Check if user is already a member
        already_member = UserBusinessProfile.objects.filter(
            user=request.user,
            business_profile=business_profile
        ).exists()
        
        if already_member:
            logger.info(f"User {request.user.email} is already a member of company {business_profile.company_name}")
            # Clean up session data
            if 'invitation_info' in request.session:
                del request.session['invitation_info']
            if 'pending_company_join' in request.session:
                del request.session['pending_company_join']
            messages.info(request, f"You are already a member of {business_profile.company_name}")
            return redirect('home')

        with transaction.atomic():
            # Mark NDA as signed
            request.user.nda_signed = True
            request.user.save()
            
            try:
                # Create UserBusinessProfile
                UserBusinessProfile.objects.create(
                    user=request.user,
                    business_profile=business_profile,
                    role=UserBusinessProfile.UserRole.VIEWER
                )
            except Exception as e:
                logger.warning(f"Failed to create UserBusinessProfile: {str(e)}")
                # If it fails due to duplicate, just proceed
                if "duplicate key value" not in str(e):
                    raise

            # Update all access permissions for this email
            DocumentAccess.objects.filter(
                email=request.user.email,
                invitation_accepted=False
            ).update(
                access_granted_user=request.user,
                invitation_accepted=True
            )

            # Mark onboarding as completed
            request.user.is_onboarding_completed = True
            request.user.save()

            # Clean up session data
            if 'invitation_info' in request.session:
                del request.session['invitation_info']
            if 'pending_company_join' in request.session:
                del request.session['pending_company_join']

            messages.success(request, f"Successfully joined {business_profile.company_name}")
            return redirect('home')

    except Exception as e:
        logger.error(f"Error joining company: {str(e)}", exc_info=True)
        messages.error(request, "An error occurred while joining the company")
        return redirect('company_choice')

logger = logging.getLogger(__name__)

@login_required
def get_presigned_url(request):
    """Generate a presigned URL for direct S3 upload using the s3_utils helper, with logging for debugging."""
    try:
        logger.info('Received request for presigned upload URL')
        data = json.loads(request.body)
        logger.info(f'Request data: {data}')
        file_name = data.get('fileName')
        file_type = data.get('fileType')
        content_type = data.get('contentType')
        
        if not all([file_name, file_type, content_type]):
            logger.error('Missing required parameters in presigned URL request')
            return JsonResponse({'error': 'Missing required parameters'}, status=400)
        
        object_key = f"kyc/{request.user.id}/{file_type}/{uuid.uuid4()}/{file_name}"
        logger.info(f'Generated S3 object key: {object_key}')
        
        success, presigned_url = generate_presigned_upload_url(object_key, content_type)
        if not success:
            logger.error(f'Failed to generate presigned upload URL: {presigned_url}')
            return JsonResponse({'error': presigned_url}, status=400)
        
        logger.info(f'Generated presigned upload URL: {presigned_url}')
        return JsonResponse({
            'uploadUrl': presigned_url,
            'fileKey': object_key
        })
    except Exception as e:
        logger.exception(f'Exception in get_presigned_url: {str(e)}')
        return JsonResponse({'error': str(e)}, status=400)