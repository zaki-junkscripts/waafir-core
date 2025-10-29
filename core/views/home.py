from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404
from django.http import HttpResponseRedirect, JsonResponse
from django.contrib import messages
from django.utils import timezone
from django.urls import reverse
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.db.models import Q
from core.utils.profile_utils import get_active_business_profile
import pycountry
import logging

from ..models import UserBusinessProfile, CompanyInvitation, Document

@login_required(login_url='login')
def root_redirect_view(request):
    """
    Root view that redirects users to the appropriate page after login
    """
    # Check if user has any business profiles
    user_business_profiles = UserBusinessProfile.objects.filter(user=request.user)
    
    if not user_business_profiles.exists():
        # User has no business profiles, redirect to onboarding
        return redirect('onboarding_step_one')
    
    # Check if user has an active business profile
    active_profile_id = request.session.get('active_business_profile_id')
    
    if active_profile_id:
        # User has an active profile, redirect to dashboard
        return redirect('dashboard')
    else:
        # User has profiles but no active one, show profile selection
        return redirect('home')

@login_required(login_url='login')
def dashboard_view(request):
    """
    Main view that shows all business profiles a user belongs to
    and any pending invitations
    """
    # Initialize empty defaults
    user_business_profiles = []
    pending_invitations = []
    
    try:
        # Get all business profiles the user is a part of
        user_business_profiles = UserBusinessProfile.objects.filter(
            user=request.user
        ).select_related('business_profile').order_by('business_profile__company_name')
        
        # Get any pending invitations for this user
        pending_invitations = CompanyInvitation.objects.filter(
            email=request.user.email,
            is_accepted=False,
            expires_at__gt=timezone.now()
        ).select_related('business_profile', 'invited_by')
        
        # Add display role to pending invitations
        for invitation in pending_invitations:
            try:
                # Get role from session or from the invitation model or default to viewer
                role = request.session.get(f'invitation_role_{invitation.token}', invitation.role or 'viewer')
                role_choices = dict(UserBusinessProfile.UserRole.choices)
                invitation.role_display = role_choices.get(role, 'Viewer')
            except Exception as e:
                # If there's an error processing an invitation, set default display role
                invitation.role_display = 'Viewer'
                # Log the error (would normally use Python's logging module)
                print(f"Error processing invitation {invitation.id}: {str(e)}")
    
    except Exception as e:
        # Log the error (would normally use Python's logging module)
        print(f"Error in dashboard_view: {str(e)}")
        # If appropriate, add an error message for the user
        messages.error(request, "There was an error loading your dashboard. Please try again later.")
    
    context = {
        'user_business_profiles': user_business_profiles,
        'pending_invitations': pending_invitations
    }
    
    return render(request, 'home.html', context)

@login_required(login_url='login')
def business_dashboard_view(request, profile_id):
    """
    View for a specific business profile dashboard
    """
    try:
        # Get the user business profile or return 404
        user_business_profile = get_object_or_404(
            UserBusinessProfile,
            id=profile_id,
            user=request.user
        )
        
        # Set this as the active profile in session
        request.session['active_business_profile_id'] = str(user_business_profile.id)
        
        # Redirect to the actual dashboard
        return redirect('dashboard')
    except Exception as e:
        # Log the error
        print(f"Error in business_dashboard_view: {str(e)}")
        messages.error(request, "There was an error accessing the business dashboard. Please try again.")
        return redirect('home')

@login_required(login_url='login')
def actual_dashboard_view(request):
    """
    The actual dashboard for a specific business profile
    """
    context = {}
    
    try:
        # Get active business profile from session
        active_profile_id = request.session.get('active_business_profile_id')
        
        if not active_profile_id:
            # If no active profile, check if user has any business profiles
            user_business_profiles = UserBusinessProfile.objects.filter(user=request.user)
            if not user_business_profiles.exists():
                # User has no business profiles, redirect to onboarding
                return redirect('onboarding_step_one')
            # User has profiles but no active one, redirect to profile selection
            return redirect('home')
        
        # Get the user business profile
        try:
            user_business_profile = UserBusinessProfile.objects.select_related(
                'business_profile'
            ).get(
                id=active_profile_id,
                user=request.user
            )
        except UserBusinessProfile.DoesNotExist:
            # If profile doesn't exist or doesn't belong to user, redirect to selection
            if 'active_business_profile_id' in request.session:
                del request.session['active_business_profile_id']
            return redirect('home')
        
        # Get all active users for this business profile EXCEPT the logged-in user
        active_users_list = UserBusinessProfile.objects.filter(
            business_profile=user_business_profile.business_profile
        ).exclude(
            user=request.user  # Exclude the logged-in user
        ).select_related('user').order_by('user__first_name', 'user__last_name')
        
        # Pagination - show 5 users per page
        page = request.GET.get('page', 1)
        paginator = Paginator(active_users_list, 10)
        
        try:
            active_users = paginator.page(page)
        except PageNotAnInteger:
            active_users = paginator.page(1)
        except EmptyPage:
            active_users = paginator.page(paginator.num_pages)

        # Get total count excluding logged-in user
        total_users = active_users_list.count()

        # Get document count
        document_count = Document.get_active_document_count(user_business_profile.business_profile)

        # Get NDA count - count users who have signed NDAs, excluding owners
        nda_count_query = UserBusinessProfile.objects.filter(
            business_profile=user_business_profile.business_profile,
            user__nda_signed=True
        ).exclude(role='owner')  # Always exclude owners from NDA count
            
        nda_count = nda_count_query.count()

        # Get real users data for the material dashboard
        users = []
        search_query = request.GET.get('search', '')
        status_filter = request.GET.get('status', 'all')
        
        # Get all users for this business profile EXCEPT the logged-in user
        user_business_profiles = UserBusinessProfile.objects.filter(
            business_profile=user_business_profile.business_profile
        ).exclude(
            user=request.user  # Exclude the logged-in user
        ).select_related('user')
        
        # Apply search filter
        if search_query:
            user_business_profiles = user_business_profiles.filter(
                Q(user__first_name__icontains=search_query) |
                Q(user__last_name__icontains=search_query) |
                Q(user__email__icontains=search_query)
            )
        
        # Apply status filter
        if status_filter == 'active':
            user_business_profiles = user_business_profiles.filter(user__is_active=True)
        elif status_filter == 'inactive':
            user_business_profiles = user_business_profiles.filter(user__is_active=False)
        
        # Order by name
        user_business_profiles = user_business_profiles.order_by('user__first_name', 'user__last_name')
        
        # Pagination - show 10 users per page
        page = request.GET.get('page', 1)
        paginator = Paginator(user_business_profiles, 10)
        
        try:
            users = paginator.page(page)
        except PageNotAnInteger:
            users = paginator.page(1)
        except EmptyPage:
            users = paginator.page(paginator.num_pages)

        # Get the active business profile from session
        user_business_profile = get_active_business_profile(request)
        # If no active profile, fallback to first profile
        if not user_business_profile:
            user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
        
        # Profile completion data for the active business profile
        profile_completion_percentage = (
            request.user.get_profile_completion_percentage_for_business_profile(user_business_profile.business_profile)
            if user_business_profile else 0
        )
        
        kyc_required = user_business_profile and user_business_profile.business_profile.requires_kyc if user_business_profile else True
        print(f"KYC required: {kyc_required}")
        # Only show profile completion banner if:
        # 1. User is the owner of the active business profile
        # 2. KYC is required for that business profile
        # 3. User hasn't completed KYC for the active business profile yet
        has_completed_kyc_for_active_profile = (
            user_business_profile and 
            request.user.has_completed_kyc_for_business_profile(user_business_profile.business_profile)
        ) if user_business_profile else False
        
        show_profile_completion = (
            user_business_profile and
            user_business_profile.role == 'owner' and
            user_business_profile.business_profile.requires_kyc and
            not has_completed_kyc_for_active_profile
        )
        
        # Import chart data functions from dashboard_utils
        from .dashboard_utils import get_chart_data, get_storage_data
        
        # Chart data for Users and NDAs
        chart_data = get_chart_data(user_business_profile)
        
        # Storage data for the storage chart
        storage_data = get_storage_data(user_business_profile)

        # Status options for dropdown
        status_options = [
            {'value': 'all', 'text': 'All'},
            {'value': 'active', 'text': 'Active'},
            {'value': 'inactive', 'text': 'Inactive'},
        ]


        # Prepare role options for dropdown component
        role_options = []
        for role, name in UserBusinessProfile.UserRole.choices:
            if role in [UserBusinessProfile.UserRole.VIEWER, UserBusinessProfile.UserRole.EDITOR]:
                role_options.append({
                    'value': role,
                    'text': name,
                })

        # Fetch pending invitations (same logic as dashboard_view)
        pending_invitations = []
        try:
            pending_invitations = CompanyInvitation.objects.filter(
                email=request.user.email,
                is_accepted=False,
                expires_at__gt=timezone.now()
            ).select_related('business_profile', 'invited_by')
            for invitation in pending_invitations:
                try:
                    role = request.session.get(f'invitation_role_{invitation.token}', invitation.role or 'viewer')
                    role_choices = dict(UserBusinessProfile.UserRole.choices)
                    invitation.role_display = role_choices.get(role, 'Viewer')
                except Exception:
                    invitation.role_display = 'Viewer'
        except Exception:
            pending_invitations = []

        # Get list of countries for KYC modal
        try:
            countries = []
            for country in pycountry.countries:
                try:
                    countries.append((country.alpha_2, country.name))
                except Exception as e:
                    logging.getLogger(__name__).warning(f"Error processing country {country}: {str(e)}")
                    continue
            
            # Sort by country name
            countries.sort(key=lambda x: x[1])
            
        except Exception as e:
            logging.getLogger(__name__).error(f"Error getting countries: {str(e)}", exc_info=True)
            countries = []

        # Get KYC profile data if available (for modal pre-population)
        kyc_profile = None
        try:
            if user_business_profile and user_business_profile.business_profile:
                from ..models import KYC_AML
                kyc_profile = KYC_AML.objects.filter(
                    business_profile=user_business_profile.business_profile
                ).first()
        except Exception as e:
            logging.getLogger(__name__).error(f"Error getting KYC profile: {str(e)}", exc_info=True)

        context = {
            'user': request.user,
            'user_business_profile': user_business_profile,
            'business_profile': user_business_profile.business_profile,
            'active_business_profile': user_business_profile,
            'active_users': active_users,
            'users': users,
            'total_users': total_users,
            'document_count': document_count,
            'nda_count': nda_count,
            'search_query': search_query,
            'status_filter': status_filter,
            'status_options': status_options,
            'profile_completion_percentage': profile_completion_percentage,
            'show_profile_completion': show_profile_completion,
            'kyc_required': kyc_required,
            'pending_invitations': pending_invitations,
            'chart_data': chart_data,
            'storage_data': storage_data,
            'role_options': role_options,
            'countries': countries,
        }
    except Exception as e:
        # Log the error
        print(f"Error in actual_dashboard_view: {str(e)}")
        messages.error(request, "There was an error loading your dashboard. Please try again later.")
        return redirect('home')
    
    return render(request, 'dashboard_material.html', context)

@login_required(login_url='login')
def set_active_profile(request, profile_id):
    """Set the active business profile in session"""
    try:
        # Verify the profile exists and belongs to the user
        user_business_profile = get_object_or_404(
            UserBusinessProfile,
            id=profile_id,
            user=request.user
        )
        
        # Set in session
        request.session['active_business_profile_id'] = str(user_business_profile.id)
        
        # Get next URL from query params or default to dashboard
        next_url = request.GET.get('next', reverse('dashboard'))
        
        messages.success(request, f"Switched to {user_business_profile.business_profile.company_name}")
        return HttpResponseRedirect(next_url)
    except Exception as e:
        # Log the error
        print(f"Error in set_active_profile: {str(e)}")
        messages.error(request, "There was an error switching profiles. Please try again.")
        return redirect('home')

@login_required(login_url='login')
def accept_invitation(request, invitation_id):
    """Accept a pending invitation"""
    if request.method != 'POST':
        return redirect('home')
    
    try:
        # Find the invitation
        invitation = get_object_or_404(
            CompanyInvitation,
            id=invitation_id,
            email=request.user.email,
            is_accepted=False,
            expires_at__gt=timezone.now()
        )
        
        # Get role from session or from the invitation model or default to viewer
        role = request.session.get(
            f'invitation_role_{invitation.token}', 
            invitation.role or UserBusinessProfile.UserRole.VIEWER
        )
        
        # Create the user business profile
        UserBusinessProfile.objects.create(
            user=request.user,
            business_profile=invitation.business_profile,
            role=role
        )
        
        # Update subscription usage tracking
        try:
            from core.models import Subscription
            subscription = invitation.business_profile.subscription
            subscription.update_usage('user_added')
        except Subscription.DoesNotExist:
            pass  # No subscription, skip tracking
        
        # Mark invitation as accepted
        invitation.is_accepted = True
        invitation.accepted_at = timezone.now()
        invitation.save()
        
        messages.success(
            request, 
            f"You have successfully joined {invitation.business_profile.company_name}"
        )
        
        try:
            # Set this as the active profile
            request.session['active_business_profile_id'] = str(
                UserBusinessProfile.objects.get(
                    user=request.user,
                    business_profile=invitation.business_profile
                ).id
            )
        except Exception as e:
            # Log the error but continue - this is not critical
            print(f"Error setting active profile in accept_invitation: {str(e)}")
        
        return redirect('dashboard')
    except Exception as e:
        # Log the error
        print(f"Error in accept_invitation: {str(e)}")
        messages.error(request, "There was an error accepting the invitation. Please try again.")
        return redirect('dashboard')

@login_required(login_url='login')
def reject_invitation(request, invitation_id):
    """Reject a pending invitation"""
    if request.method != 'POST':
        return redirect('dashboard')
    
    try:
        # Find the invitation
        invitation = get_object_or_404(
            CompanyInvitation,
            id=invitation_id,
            email=request.user.email,
            is_accepted=False
        )
        
        # Store company name before deletion for message
        company_name = invitation.business_profile.company_name
        
        # Delete the invitation
        invitation.delete()
        
        messages.info(request, f"Invitation from {company_name} rejected")
    except Exception as e:
        # Log the error
        print(f"Error in reject_invitation: {str(e)}")
        messages.error(request, "There was an error rejecting the invitation. Please try again.")
    
    return redirect('dashboard')

@login_required(login_url='login')
def get_invitation_notifications(request):
    """AJAX endpoint to get pending invitation notifications"""
    try:
        pending_invitations_count = CompanyInvitation.objects.filter(
            email=request.user.email,
            is_accepted=False,
            expires_at__gt=timezone.now()
        ).count()
        
        return JsonResponse({
            'pending_invitations_count': pending_invitations_count
        })
    except Exception as e:
        # Log the error
        print(f"Error in get_invitation_notifications: {str(e)}")
        # Return 0 counts in case of error
        return JsonResponse({
            'pending_invitations_count': 0,
            'error': 'Could not retrieve notification counts'
        }, status=500)
