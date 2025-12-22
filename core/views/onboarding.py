from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from ..models import BusinessProfile, KYC_AML, Invoice, Shareholders, Dataroom, DocumentAccess, UserBusinessProfile
from datetime import datetime
from django.core.exceptions import ValidationError
from django.core.validators import validate_email, URLValidator
from ..utils.s3_utils import upload_file_to_s3, generate_presigned_upload_url, get_presigned_document_url
from ..utils.file_validators import FileValidators
from ..utils.validators import validate_text_field
from core.utils.settings_helper import is_kyc_required, is_analytics_dashboard_enabled_globally
import base64
import re
import logging
from django.db import transaction
from django.urls import reverse
from django.http import HttpResponseBadRequest, JsonResponse
from core.models import CompanyInvitation
from django.utils import timezone
import boto3
from django.conf import settings
import requests
import json
import uuid
import os
import pycountry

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
        return redirect(request.user.current_onboarding_url)
    
    # Check if user has a pending transaction invitation (should create investor profile)
    transaction_invitation_token = request.session.get('transaction_invitation_token')
    transaction_invitation_email = request.session.get('transaction_invitation_email')
    has_transaction_invitation = False
    
    if transaction_invitation_token and transaction_invitation_email:
        from core.models import TransactionAccess
        transaction_access = TransactionAccess.objects.filter(
            invitation_token=transaction_invitation_token,
            email=transaction_invitation_email,
            invitation_accepted=False
        ).first()
        has_transaction_invitation = transaction_access is not None
    
    if request.method == 'POST':
        company_name = request.POST.get('company_name')
        address = request.POST.get('address')
        website = request.POST.get('website')
        business_segment = request.POST.get('business_segment')
        countries_operated = request.POST.get('countries_operated')
        team_size = request.POST.get('team_size')
        founded_date = request.POST.get('founded_date')
        user_type = request.POST.get('user_profile_type')
        
        # Field-level validation to support inline help_text
        errors = {}
        if not company_name:
            errors['company_name'] = 'Company name is required'
        else:
            # Validate company name - only allowed characters
            try:
                validate_text_field(company_name, 'Company name', field_type='company_name')
            except ValidationError as e:
                errors['company_name'] = ' '.join(e.messages) if hasattr(e, 'messages') else str(e)
        
        if not address:
            errors['address'] = 'Company address is required'
        else:
            # Validate address - only allowed characters
            try:
                validate_text_field(address, 'Company address', field_type='address')
            except ValidationError as e:
                errors['address'] = ' '.join(e.messages) if hasattr(e, 'messages') else str(e)
        if not website:
            errors['website'] = 'Company website is required'
        else:
            try:
                URLValidator(schemes=['http', 'https'])(website)
            except ValidationError:
                errors['website'] = 'Please enter a valid URL (e.g., https://www.example.com)'
        if not user_type:
            errors['user_profile_type'] = 'Please select a profile type'
        if not business_segment:
            errors['business_segment'] = 'Please select your business stage'
        if not countries_operated:
            errors['countries_operated'] = 'Please select your country'
        if not team_size:
            errors['team_size'] = 'Team size is required'
        else:
            try:
                team_size_int = int(team_size)
                if team_size_int < 1:
                    errors['team_size'] = 'Team size must be a positive number (at least 1)'
            except (TypeError, ValueError):
                errors['team_size'] = 'Team size must be a valid number'
        if not founded_date:
            errors['founded_date'] = 'Founded date is required'
        
        if errors:
            # Prepare options and countries for re-render
            business_stage_options = [
                ("seed", "Seed"),
                ("early_stage", "Early Stage"),
                ("growth_stage", "Growth Stage"),
                ("expansion_stage", "Expansion Stage"),
            ]
            profile_type_options = [
                (BusinessProfile.UserProfileType.INVESTOR.value, "Investor"),
                (BusinessProfile.UserProfileType.STARTUP.value, "Startup"),
            ]

            try:
                countries = []
                for country in pycountry.countries:
                    try:
                        countries.append((country.alpha_2, country.name))
                    except Exception as e:
                        logger.warning(f"Error processing country {country}: {str(e)}")
                        continue
                countries.sort(key=lambda x: x[1])
            except Exception as e:
                logger.error(f"Error getting countries: {str(e)}", exc_info=True)
                countries = []

            context = {
                'errors': errors,
                'current_step': 1,
                'business_stage_options': business_stage_options,
                'profile_type_options': profile_type_options,
                'countries': countries,
                'values': {
                    'company_name': company_name or '',
                    'website': website or '',
                    'address': address or '',
                    'user_profile_type': user_type or '',
                    'business_segment': business_segment or '',
                    'team_size': team_size or '',
                    'countries_operated': countries_operated or '',
                    'founded_date': founded_date or '',
                }
            }
            return render(request, 'onboarding/step_one.html', context)
        
        # Validate user type
        valid_types = {
            BusinessProfile.UserProfileType.INVESTOR.value,
            BusinessProfile.UserProfileType.STARTUP.value
        }
        
        if user_type not in valid_types:
            logger.error(f"Invalid user type: {user_type}")
            messages.error(request, 'Invalid user type selected.')
            return render(request, 'onboarding/step_one.html', {'current_step': 1})
        
        # Check if user has transaction invitation - must be investor
        transaction_invitation_token = request.session.get('transaction_invitation_token')
        transaction_invitation_email = request.session.get('transaction_invitation_email')
        if transaction_invitation_token and transaction_invitation_email:
            from core.models import TransactionAccess
            transaction_access = TransactionAccess.objects.filter(
                invitation_token=transaction_invitation_token,
                email=transaction_invitation_email,
                invitation_accepted=False
            ).first()
            
            if transaction_access and user_type != BusinessProfile.UserProfileType.INVESTOR.value:
                messages.error(request, 'You must create an investor profile to accept this transaction invitation.')
                # Re-render with investor type pre-selected
                business_stage_options = [
                    ("seed", "Seed"),
                    ("early_stage", "Early Stage"),
                    ("growth_stage", "Growth Stage"),
                    ("expansion_stage", "Expansion Stage"),
                ]
                profile_type_options = [
                    (BusinessProfile.UserProfileType.INVESTOR.value, "Investor"),
                    (BusinessProfile.UserProfileType.STARTUP.value, "Startup"),
                ]
                try:
                    countries = []
                    for country in pycountry.countries:
                        try:
                            countries.append((country.alpha_2, country.name))
                        except Exception as e:
                            logger.warning(f"Error processing country {country}: {str(e)}")
                            continue
                    countries.sort(key=lambda x: x[1])
                except Exception as e:
                    logger.error(f"Error getting countries: {str(e)}", exc_info=True)
                    countries = []
                
                context = {
                    'errors': {'user_profile_type': 'You must select Investor to accept the transaction invitation.'},
                    'current_step': 1,
                    'business_stage_options': business_stage_options,
                    'profile_type_options': profile_type_options,
                    'countries': countries,
                    'values': {
                        'company_name': company_name or '',
                        'website': website or '',
                        'address': address or '',
                        'user_profile_type': BusinessProfile.UserProfileType.INVESTOR.value,  # Force investor
                        'business_segment': business_segment or '',
                        'team_size': team_size or '',
                        'countries_operated': countries_operated or '',
                        'founded_date': founded_date or '',
                    },
                    'transaction_invitation': True
                }
                return render(request, 'onboarding/step_one.html', context)
        
        try:
            # Convert string date to datetime object
            try:
                # First try YYYY-MM format
                founded_date = datetime.strptime(founded_date, '%Y-%m').date()
            except ValueError:
                # Then try YYYY-MM-DD format
                founded_date = datetime.strptime(founded_date, '%Y-%m-%d').date()
            
            team_size = int(team_size)
            
            # Double-check team size is positive (safety check)
            if team_size < 1:
                logger.warning(f"Invalid team size detected: {team_size}")
                messages.error(request, 'Team size must be a positive number (at least 1).')
                return render(request, 'onboarding/step_one.html', {'current_step': 1})
            
            # Validate founded date is not in the future
            today = datetime.now().date()
            if founded_date > today:
                logger.warning(f"Future founded date selected: {founded_date}")
                messages.error(request, 'Founded date cannot be in the future.')
                return render(request, 'onboarding/step_one.html', {'current_step': 1, 'errors': {'founded_date': 'Founded date cannot be in the future'}})
            
            # return redirect('onboarding_step_two')
            # Create business profile with KYC requirement and analytics dashboard from global settings
            business_profile = BusinessProfile.objects.create(
                owner=request.user,  # Only use owner, not user
                company_name=company_name,
                address=address,
                website=website,
                business_segment=business_segment,
                countries_operated=countries_operated,
                team_size=team_size,
                founded_date=founded_date,
                user_profile_type=user_type,
                requires_kyc=is_kyc_required(),  # Set based on global settings
                analytics_dashboard_enabled=is_analytics_dashboard_enabled_globally()  # Set based on global settings
            )

            # Create UserBusinessProfile for owner
            user_business_profile_link = UserBusinessProfile.objects.create(
                user=request.user,
                business_profile=business_profile,
                role=UserBusinessProfile.UserRole.OWNER
            )

            # Set this as the active business profile for subsequent steps (e.g., subscription)
            try:
                request.session['active_business_profile_id'] = str(user_business_profile_link.id)
            except Exception:
                pass

            # Create dataroom only for startups (investors don't need datarooms)
            if business_profile.is_startup():
                dataroom = Dataroom.objects.create(
                    name=f"{company_name}'s Dataroom",
                    business_profile=business_profile
                )
            
            # If user has a pending transaction invitation and created investor profile, link it
            if transaction_invitation_token and business_profile.is_investor():
                from core.models import TransactionAccess
                transaction_access = TransactionAccess.objects.filter(
                    invitation_token=transaction_invitation_token,
                    email=request.user.email,
                    invitation_accepted=False
                ).first()
                
                if transaction_access:
                    # Link the transaction access to the investor business profile
                    transaction_access.investor = business_profile
                    transaction_access.invitation_accepted = True
                    transaction_access.save()
                    
                    # Clear session variables
                    request.session.pop('transaction_invitation_token', None)
                    request.session.pop('transaction_invitation_email', None)
                    request.session.save()
                    
                    logger.info(f"Linked transaction access {transaction_access.id} to investor profile {business_profile.id} for user {request.user.email}")
            
            # If this is an investor, create a special investor subscription
            if user_type == BusinessProfile.UserProfileType.INVESTOR.value:
                from core.models import SubscriptionPlan, Subscription, UNLIMITED
                from django.utils import timezone
                from datetime import timedelta
                
                # Create a special investor plan (not stored in SubscriptionPlan table)
                # This is a virtual plan for investors only
                investor_plan_data = {
                    'name': 'investor',
                    'stripe_price_id': 'investor_access',
                    'storage_limit_gb': 1,
                    'bandwidth_limit_gb': 5,
                    'max_file_size_mb': 10,
                    'max_users': UNLIMITED,
                    'max_transactions': UNLIMITED,
                    'monthly_price': 0,
                    'annual_price': 0,
                    'is_active': True
                }
                
                # Create investor subscription directly without using SubscriptionPlan
                Subscription.objects.create(
                    business_profile=business_profile,
                    stripe_customer_id=f'investor_customer_{business_profile.id}',
                    stripe_subscription_id=f'investor_subscription_{business_profile.id}',
                    stripe_price_id='investor_access',
                    plan=None,  # No plan reference for investors
                    status='active',
                    current_period_start=timezone.now(),
                    current_period_end=timezone.now() + timedelta(days=3650)  # 10 years (essentially unlimited)
                )
                logger.info(f"Assigned investor access to profile: {company_name}")
            
            # If this is a startup, create lender and store API key (non-blocking)
            if business_profile.is_startup() and getattr(settings, 'WAAFIR_MASTER_API_KEY', ''):
                try:
                    payload = {
                        "startup_id": str(business_profile.id),
                        "lender_name": business_profile.company_name,
                        "country": countries_operated.split(',')[0].strip() if countries_operated else "",
                        "status": "Active"
                    }

                    headers = {
                        "accept": "application/json",
                        "Content-Type": "application/json",
                        "X-Master-API-Key": settings.WAAFIR_MASTER_API_KEY,
                    }

                    url = f"{getattr(settings, 'WAAFIR_API_URL', 'http://localhost:8001')}/lenders"
                    http_timeout = getattr(settings, 'HTTP_REQUEST_TIMEOUT_SHORT', 10)  # 10 seconds
                    resp = requests.post(url, json=payload, headers=headers, timeout=http_timeout)
                    if resp.status_code in (200, 201):
                        body = resp.json()
                        api_key = body.get("data", {}).get("lender_api_key")
                        if api_key:
                            business_profile.set_lender_api_key(api_key)
                            business_profile.save(update_fields=["lender_api_key_encrypted", "updated_at"]) 
                        else:
                            logger.warning("Lender API response missing api_key field")
                    else:
                        logger.error(f"Lender API error: status={resp.status_code}, body={resp.text}")
                except Exception as e:
                    logger.error(f"Failed to create lender/store key: {str(e)}", exc_info=True)

            return redirect('onboarding_step_two')
            
        except (ValueError, TypeError) as e:
            logger.error(f"Error creating business profile - ValueError/TypeError: {str(e)}")
            messages.error(request, 'Invalid data provided. Please check your inputs.')
            return render(request, 'onboarding/step_one.html', {'current_step': 1})
        except Exception as e:
            logger.error(f"Unexpected error creating business profile: {str(e)}", exc_info=True)
            messages.error(request, 'An unexpected error occurred. Please try again.')
            return render(request, 'onboarding/step_one.html', {'current_step': 1})
    
    # Get list of countries with their codes and names
    try:
        countries = []
        for country in pycountry.countries:
            try:
                countries.append((country.alpha_2, country.name))
            except Exception as e:
                logger.warning(f"Error processing country {country}: {str(e)}")
                continue
        
        # Sort by country name
        countries.sort(key=lambda x: x[1])
        
    except Exception as e:
        logger.error(f"Error getting countries: {str(e)}", exc_info=True)
        countries = []
    
    business_stage_options = [
        ("seed", "Seed"),
        ("early_stage", "Early Stage"),
        ("growth_stage", "Growth Stage"),
        ("expansion_stage", "Expansion Stage"),
    ]

    # Check for transaction invitation to pre-select investor type and disable startup option
    transaction_invitation_token = request.session.get('transaction_invitation_token')
    transaction_invitation_email = request.session.get('transaction_invitation_email')
    has_transaction_invitation = False
    
    if transaction_invitation_token and transaction_invitation_email:
        from core.models import TransactionAccess
        transaction_access = TransactionAccess.objects.filter(
            invitation_token=transaction_invitation_token,
            email=transaction_invitation_email,
            invitation_accepted=False
        ).first()
        has_transaction_invitation = transaction_access is not None
    
    # If user has transaction invitation, only show Investor option (disable Startup)
    if has_transaction_invitation:
        profile_type_options = [
            (BusinessProfile.UserProfileType.INVESTOR.value, "Investor"),
        ]
        initial_values = {
            'user_profile_type': BusinessProfile.UserProfileType.INVESTOR.value
        }
    else:
        profile_type_options = [
            (BusinessProfile.UserProfileType.INVESTOR.value, "Investor"),
            (BusinessProfile.UserProfileType.STARTUP.value, "Startup"),
        ]
        initial_values = {}

    # Get global KYC setting for template
    kyc_required_globally = is_kyc_required()
    
    # Check if user is investor (for stepper display)
    is_investor = False
    if request.user.has_business_profile:
        user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
        if user_business_profile and user_business_profile.business_profile:
            is_investor = user_business_profile.business_profile.is_investor()
    
    context = {
        'valid_types': {
            'investor': BusinessProfile.UserProfileType.INVESTOR.value,
            'startup': BusinessProfile.UserProfileType.STARTUP.value
        },
        'countries': countries,
        'values': initial_values,
        'transaction_invitation': has_transaction_invitation,
        'debug': True,  # Enable debug mode
        'current_step': 1,
        'business_stage_options': business_stage_options,
        'profile_type_options': profile_type_options,
        'kyc_required_globally': kyc_required_globally,
        'is_investor': is_investor,
    }
    return render(request, 'onboarding/step_one.html', context)

@login_required(login_url='login')
def onboarding_step_two(request):
    logger = logging.getLogger(__name__)
    
    # If user has already signed NDA, redirect appropriately
    if request.user.nda_signed:
        # If user is joining a company, redirect back to join process
        if request.session.get('pending_company_join'):
            request.session['pending_company_join'] = False  # Clear the pending flag
            return redirect('join_company')

        # Decide path by profile type
        user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
        if user_business_profile and user_business_profile.business_profile:
            business_profile = user_business_profile.business_profile
            is_owner = business_profile.owner_id == request.user.id

            if business_profile.is_investor():
                # Investors skip subscription; go to KYC if required or complete onboarding otherwise
                if business_profile.requires_kyc:
                    return redirect('onboarding_step_three')
                request.user.update_onboarding_status()
                return redirect('dashboard')
            if is_owner:
                # Startups must choose a plan before KYC
                return redirect('onboarding_subscription')
            # Non-owners shouldn't manage billing; complete onboarding
            request.user.update_onboarding_status()
            return redirect('dashboard')

        # Fallback
        return redirect('onboarding_subscription')
    
    if request.method == 'POST':
        accept_nda = request.POST.get('accept_nda') == 'true'
        
        if accept_nda:
            request.user.nda_signed = True
            request.user.nda_signed_date = timezone.now()
            request.user.save()
            
            # If user is joining a company, redirect back to join process
            if request.session.get('pending_company_join'):
                request.session['pending_company_join'] = False  # Clear the pending flag
                return redirect('join_company')

            # Route based on profile type after accepting NDA
            user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
            if user_business_profile and user_business_profile.business_profile:
                business_profile = user_business_profile.business_profile
                is_owner = business_profile.owner_id == request.user.id

                if business_profile.is_investor():
                    # Investors: go to KYC if required, else finish
                    if business_profile.requires_kyc:
                        return redirect('onboarding_step_three')
                    request.user.update_onboarding_status()
                    return redirect('dashboard')
                if is_owner:
                    # Startups: proceed to mandatory subscription step
                    return redirect('onboarding_subscription')
                request.user.update_onboarding_status()
                return redirect('dashboard')

            # Fallback to subscription if profile not resolved yet
            return redirect('onboarding_subscription')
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
    
    # Get global KYC setting for template consistency
    kyc_required_globally = is_kyc_required()
    
    # Check if user is investor (for stepper display)
    is_investor = False
    if request.user.has_business_profile:
        user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
        if user_business_profile and user_business_profile.business_profile:
            is_investor = user_business_profile.business_profile.is_investor()
    
    return render(request, 'onboarding/step_two.html', {
        'company_name': company_name, 
        'current_step': 2,
        'kyc_required_globally': kyc_required_globally,
        'is_investor': is_investor,
    })

@login_required(login_url='login')
def onboarding_step_three(request):
    logger = logging.getLogger(__name__)
    # Only ensure previous steps are completed, but don't require KYC to not be completed yet
    if not request.user.has_business_profile or not request.user.nda_signed:
        return redirect(request.user.current_onboarding_url)
    
    # Get global KYC setting for template consistency
    kyc_required_globally = is_kyc_required()
    
    # Initialize context with empty form data
    context = {
        'form_data': {},
        'errors': {},
        'current_step': 4,
        'kyc_required_globally': kyc_required_globally
    }

    # Provide countries list for styled dropdown
    try:
        countries = []
        for country in pycountry.countries:
            try:
                countries.append((country.alpha_2, country.name))
            except Exception:
                continue
        countries.sort(key=lambda x: x[1])
    except Exception as e:
        logger = logging.getLogger(__name__)
        logger.error(f"Error getting countries for step three: {str(e)}", exc_info=True)
        countries = []
    context['countries'] = countries
    
    # Get the business profile using owner field instead of user
    try:
        business_profile = BusinessProfile.objects.get(owner=request.user)
    except BusinessProfile.DoesNotExist:
        messages.error(request, 'Business profile not found.')
        return redirect('onboarding_step_one')
    
    # Check if KYC is actually required for this business profile
    # If not required, complete onboarding and redirect to dashboard
    if not business_profile.requires_kyc:
        request.user.update_onboarding_status()
        return redirect('dashboard')
    
    # Check if user is investor (for stepper display)
    is_investor = business_profile.is_investor()
    context['is_investor'] = is_investor
    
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
                    shareholder_emails = []
                    shareholder_pictures = []
                    shareholder_address_proofs = []
                    
                    for shareholder in shareholders:
                        shareholder_names.append(shareholder.shareholder_name)
                        shareholder_phones.append(shareholder.shareholder_phone)
                        shareholder_emails.append(shareholder.shareholder_email)
                        shareholder_pictures.append(shareholder.shareholder_picture)
                        shareholder_address_proofs.append(shareholder.shareholder_address_proof)
                    
                    context['form_data'].update({
                        'shareholder_names': shareholder_names,
                        'shareholder_phones': shareholder_phones,
                        'shareholder_emails': shareholder_emails,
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
            'shareholder_emails': request.POST.getlist('shareholder_emails[]'),
        }
        logger.info(f"Form data: {context['form_data']}")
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
            field_value = request.POST.get(field)
            if not field_value:
                context['errors'][field] = f'{label} is required'
            else:
                # Validate text fields - only allowed characters (excluding email and phone)
                if field == 'registration_number':
                    try:
                        validate_text_field(field_value, label, field_type='registration_number')
                    except ValidationError as e:
                        context['errors'][field] = ' '.join(e.messages) if hasattr(e, 'messages') else str(e)
                elif field == 'registration_address':
                    try:
                        validate_text_field(field_value, label, field_type='address')
                    except ValidationError as e:
                        context['errors'][field] = ' '.join(e.messages) if hasattr(e, 'messages') else str(e)
                elif field == 'invoice_contact_name':
                    try:
                        validate_text_field(field_value, label, field_type='name')
                    except ValidationError as e:
                        context['errors'][field] = ' '.join(e.messages) if hasattr(e, 'messages') else str(e)

        # Get file references from form data
        file_references = {
            'registration_certificate': request.POST.get('registration_certificate'),
            'group_structure_file': request.POST.get('group_structure_file'),
            'shareholder_file': request.POST.get('shareholder_file'),
            'shareholder_pictures': request.POST.getlist('shareholder_pictures[]'),
            'shareholder_address_proofs': request.POST.getlist('shareholder_address_proofs[]')
        }

        # Validate file references exist
        required_files = {
            'registration_certificate': 'Registration Certificate',
            'group_structure_file': 'Group Structure Document',
            'shareholder_file': 'Shareholder List'
        }
        
        for field, label in required_files.items():
            if not file_references[field]:
                context['errors'][field] = f'{label} is required'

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
        shareholder_emails = request.POST.getlist('shareholder_emails[]')
        shareholder_pictures = file_references['shareholder_pictures']
        shareholder_address_proofs = file_references['shareholder_address_proofs']

        if any([shareholder_names, shareholder_phones, shareholder_emails, shareholder_pictures, shareholder_address_proofs]):
            if not (len(shareholder_names) == len(shareholder_phones) == len(shareholder_emails) == len(shareholder_pictures) == len(shareholder_address_proofs)):
                context['errors']['shareholders'] = 'Please provide complete information for all shareholders'
            else:
                # Validate each shareholder's data
                for idx, (name, phone, email) in enumerate(zip(shareholder_names, shareholder_phones, shareholder_emails)):
                    if not name:
                        context['errors'][f'shareholder_name_{idx}'] = 'Shareholder name is required'
                    else:
                        # Validate shareholder name - only allowed characters
                        try:
                            validate_text_field(name, 'Shareholder name', field_type='name')
                        except ValidationError as e:
                            context['errors'][f'shareholder_name_{idx}'] = ' '.join(e.messages) if hasattr(e, 'messages') else str(e)
                    if not re.match(phone_pattern, phone):
                        context['errors'][f'shareholder_phone_{idx}'] = 'Invalid phone number format'
                    try:
                        validate_email(email)
                    except ValidationError:
                        context['errors'][f'shareholder_email_{idx}'] = 'Invalid email format'

        # If there are validation errors, return JSON for AJAX requests
        if context['errors']:
            # Check if this is an AJAX/fetch request
            is_ajax = (
                request.headers.get('X-Requested-With') == 'XMLHttpRequest' or
                request.content_type == 'multipart/form-data'
            )
            
            if is_ajax:
                return JsonResponse({
                    'success': False,
                    'errors': context['errors'],
                    'message': 'Please correct the errors below and try again.'
                }, status=400)
            
            # For regular form submissions, add error message and re-render
            messages.error(request, 'Please correct the errors below and try again.')
            context['current_step'] = 3
            return render(request, 'onboarding/step_three.html', context)
        
        # No errors - proceed with saving
        try:
            if is_update:
                # Update existing KYC profile
                kyc_profile = KYC_AML.objects.get(business_profile=business_profile)
                kyc_profile.registration_country_id = request.POST['registration_country_id']
                kyc_profile.registration_number = request.POST['registration_number']
                kyc_profile.registration_address = request.POST['registration_address']
                
                # Update files only if new ones were uploaded
                if file_references['registration_certificate']:
                    kyc_profile.registration_certificate = file_references['registration_certificate']
                if file_references['group_structure_file']:
                    kyc_profile.group_structure_file = file_references['group_structure_file']
                if file_references['shareholder_file']:
                    kyc_profile.shareholder_file = file_references['shareholder_file']
                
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
                # Create new KYC/AML profile with file references
                kyc_profile = KYC_AML.objects.create(
                    business_profile=business_profile,
                    registration_country_id=request.POST['registration_country_id'],
                    registration_number=request.POST['registration_number'],
                    registration_address=request.POST['registration_address'],
                    registration_certificate=file_references['registration_certificate'],
                    group_structure_file=file_references['group_structure_file'],
                    shareholder_file=file_references['shareholder_file']
                )
                
                # Create Invoice Contact
                invoice = Invoice.objects.create(
                    kyc_id=kyc_profile,
                    contact_name=request.POST['invoice_contact_name'],
                    contact_email=request.POST['invoice_contact_email'],
                    contact_phone=request.POST['invoice_contact_phone']
                )
            
            if shareholder_names:  # Check if there are any names to process
                for idx, (name, phone, email, picture, proof) in enumerate(zip(
                    shareholder_names,
                    shareholder_phones,
                    shareholder_emails,
                    shareholder_pictures,
                    shareholder_address_proofs
                )):
                    if name and phone and email and picture and proof:
                        Shareholders.objects.create(
                            kyc_id=kyc_profile,
                            shareholder_name=name,
                            shareholder_phone=phone,
                            shareholder_email=email,
                            shareholder_picture=picture,
                            shareholder_address_proof=proof
                        )
                    else:
                        logger.warning(f"Skipping shareholder {idx} - missing required data: name='{name}', phone='{phone}', email='{email}', picture='{picture}', proof='{proof}'")
            else:
                logger.info("No shareholder names found, skipping shareholder creation")
            
            messages.success(request, 'KYC/AML information submitted successfully!')
            if is_update:
                return redirect('profile_view')
            else:
                return redirect('/dashboard')
            
        except Exception as e:
            logger.error(f"Error saving KYC/AML information: {str(e)}", exc_info=True)
            # Check if this is an AJAX request for error response
            is_ajax = (
                request.headers.get('X-Requested-With') == 'XMLHttpRequest' or
                request.content_type == 'multipart/form-data'
            )
            if is_ajax:
                return JsonResponse({
                    'success': False,
                    'errors': {'general': f'An error occurred while saving your information: {str(e)}'},
                    'message': 'An error occurred while saving your information.'
                }, status=500)
            messages.error(request, f'An error occurred while saving your information: {str(e)}')
    
    context['current_step'] = 4
    return render(request, 'onboarding/step_three.html', context)

def company_choice_view(request):
    """View for choosing between joining an existing company or creating a new one"""
    logger = logging.getLogger(__name__)
    
    # If no invitation info in session, redirect to regular onboarding
    invitation_info = request.session.get('invitation_info')
    
    if not invitation_info:
        logger.warning("No invitation info found in session")
        messages.error(request, "No valid invitation found.")
        return redirect('onboarding_step_one')

    # Check if the invitation is valid
    try:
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
        
    except Exception as e:
        logger.error(f"Error in company choice view: {str(e)}", exc_info=True)
        messages.error(request, "Invalid invitation. Please request a new one.")
        if 'invitation_info' in request.session:
            del request.session['invitation_info']
        return redirect('onboarding_step_one')

    return render(request, 'onboarding/company_choice.html', {
        'invitation_info': invitation_info,
        'current_step': 1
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
                # Clean up session data
                if 'invitation_info' in request.session:
                    del request.session['invitation_info']
                if 'pending_company_join' in request.session:
                    del request.session['pending_company_join']
                messages.info(request, f"You are already a member of {business_profile.company_name}")
                return redirect('dashboard')

            # Mark NDA as signed for invited users
            request.user.nda_signed = True
            request.user.save()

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
                ubp = UserBusinessProfile.objects.create(
                    user=request.user,
                    business_profile=business_profile,
                    role=UserBusinessProfile.UserRole.VIEWER
                )
                try:
                    request.session['active_business_profile_id'] = str(ubp.id)
                except Exception:
                    pass
            except Exception as e:
                logger.warning(f"Failed to create UserBusinessProfile: {str(e)}")
                # If it fails due to duplicate, just proceed
                if "duplicate key value" not in str(e):
                    raise

            # Mark onboarding as completed for invited users
            request.user.is_onboarding_completed = True
            request.user.save()

            # Clean up session data
            if 'invitation_info' in request.session:
                del request.session['invitation_info']
            if 'pending_company_join' in request.session:
                del request.session['pending_company_join']

            messages.success(request, f'Welcome to {business_profile.company_name}! You now have access to shared documents.')
            return redirect('dashboard')

    except Exception as e:
        logger.error(f"Error joining company: {str(e)}", exc_info=True)
        messages.error(request, 'Failed to join company. Please try again.')
        return redirect('company_choice')

@login_required(login_url='login')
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
                # Clean up session data
                if 'invitation_info' in request.session:
                    del request.session['invitation_info']
                if 'pending_company_join' in request.session:
                    del request.session['pending_company_join']
                messages.info(request, "You are already a member of this company")
                return redirect('dashboard')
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
            # Clean up session data
            if 'invitation_info' in request.session:
                del request.session['invitation_info']
            if 'pending_company_join' in request.session:
                del request.session['pending_company_join']
            messages.info(request, f"You are already a member of {business_profile.company_name}")
            return redirect('dashboard')

        with transaction.atomic():
            # Mark NDA as signed
            request.user.nda_signed = True
            request.user.nda_signed_date = timezone.now()
            request.user.save()
            
            try:
                # Create UserBusinessProfile
                ubp = UserBusinessProfile.objects.create(
                    user=request.user,
                    business_profile=business_profile,
                    role=UserBusinessProfile.UserRole.VIEWER
                )
                try:
                    request.session['active_business_profile_id'] = str(ubp.id)
                except Exception:
                    pass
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
            return redirect('dashboard')

    except Exception as e:
        logger.error(f"Error joining company: {str(e)}", exc_info=True)
        messages.error(request, "An error occurred while joining the company")
        return redirect('company_choice')

logger = logging.getLogger(__name__)

@login_required(login_url='login')
def get_presigned_url(request):
    """Generate a presigned URL for direct S3 upload with file content validation"""
    try:
        data = json.loads(request.body)
        file_name = data.get('fileName')
        file_type = data.get('fileType')
        content_type = data.get('contentType')
        file_content_base64 = data.get('fileContent')  # First bytes of file in base64
        
        if not all([file_name, file_type, content_type]):
            logger.error('Missing required parameters in presigned URL request')
            return JsonResponse({'error': 'Missing required parameters'}, status=400)
        
        # Get business profile through UserBusinessProfile
        user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
        if not user_business_profile or not user_business_profile.business_profile:
            return JsonResponse({'error': 'No business profile found'}, status=400)
        
        business_profile = user_business_profile.business_profile
        
        # Generate unique filename with extension
        file_extension = os.path.splitext(file_name)[1]
        
        # Normalize field name for validation (map modal names to actual field names)
        field_name_mapping = {
            'modal_shareholder_picture': 'shareholder_picture',
            'modal_shareholder_address': 'shareholder_address_proof',
            'shareholder_pictures[]': 'shareholder_picture',
            'shareholder_address_proofs[]': 'shareholder_address_proof',
        }
        normalized_field_name = field_name_mapping.get(file_type, file_type)
        
        # Validate file content if provided (security check)
        if file_content_base64:
            try:
                FileValidators.validate_file_content_from_base64(
                    file_content_base64,
                    normalized_field_name,
                    file_extension
                )
            except ValidationError as e:
                logger.warning(f'File content validation failed for {file_name}: {str(e)}')
                return JsonResponse({
                    'error': str(e),
                    'code': 'INVALID_FILE_CONTENT'
                }, status=400)
        else:
            logger.warning(f'No file content provided for validation: {file_name}')
            # In production, you might want to require file content validation
            # For now, we'll allow it but log a warning
        
        unique_filename = f"{file_type}-{uuid.uuid4()}{file_extension}"
        
        # Create folder structure: profile_type-uuid/onboarding/document_type/filename
        # Convert business_profile.id to string since it's a UUID
        object_key = f"{business_profile.user_profile_type}-{str(business_profile.id)}/onboarding/{unique_filename}"
        
        success, presigned_url = generate_presigned_upload_url(object_key, content_type)
        if not success:
            logger.error(f'Failed to generate presigned upload URL: {presigned_url}')
            return JsonResponse({'error': presigned_url}, status=400)
        
        return JsonResponse({
            'uploadUrl': presigned_url,
            'fileKey': object_key,
            'sseAlgorithm': settings.AWS_S3_SERVER_SIDE_ENCRYPTION,
            'sseKmsKeyId': settings.AWS_CMK_KEY_ID
        })
    except ValidationError as e:
        logger.error(f'Validation error in get_presigned_url: {str(e)}')
        return JsonResponse({'error': str(e), 'code': 'VALIDATION_ERROR'}, status=400)
    except Exception as e:
        logger.exception(f'Exception in get_presigned_url: {str(e)}')
        return JsonResponse({'error': 'An error occurred while processing your request'}, status=400)
