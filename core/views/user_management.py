from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.db.models import Q
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.conf import settings
from django.contrib import messages
from django.utils import timezone
import uuid
import logging
from ..models import CustomUser, BusinessProfile, UserBusinessProfile, CompanyInvitation, KYC_AML, Shareholders, Invoice
from ..utils.theme import ThemeColors
from .onboarding import onboarding_step_three
from core.utils.url_utils import get_invitation_url

# Set up logger
logger = logging.getLogger(__name__)

@login_required(login_url='login')
def user_list(request):
    """View for listing users in the organization"""
    # Get the active business profile from session instead of first one
    active_profile_id = request.session.get('active_business_profile_id')
    
    logger.info(f"User {request.user.email} (ID: {request.user.id}) attempting to access user management")
    logger.debug(f"Active business profile ID from session: {active_profile_id}")
    
    if active_profile_id:
        try:
            user_business_profile = UserBusinessProfile.objects.select_related('business_profile').filter(
                id=active_profile_id,
                user=request.user
            ).first()
            
            if not user_business_profile:
                logger.warning(f"Active business profile ID {active_profile_id} not found for user {request.user.email}, falling back to first profile")
                # Clear invalid session data
                if 'active_business_profile_id' in request.session:
                    del request.session['active_business_profile_id']
                # Fall back to first profile
                user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
                if user_business_profile:
                    logger.info(f"Fallback to first profile: {user_business_profile.business_profile.company_name} (ID: {user_business_profile.business_profile.id}), user role: {user_business_profile.role}")
        except Exception as e:
            logger.error(f"Error retrieving business profile: {str(e)}")
            # Fall back to first profile
            user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
    else:
        # Fall back to first profile if no active profile is set
        logger.info(f"No active business profile set for user {request.user.email}, using first profile")
        user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
        if user_business_profile:
            logger.info(f"Using first profile: {user_business_profile.business_profile.company_name} (ID: {user_business_profile.business_profile.id}), user role: {user_business_profile.role}")
    
    if not user_business_profile:
        logger.warning(f"No business profile found for user {request.user.email}, redirecting to onboarding")
        return redirect('onboarding_step_one')
    
    # Check if user has editor access or is the owner
    is_editor = user_business_profile.role == UserBusinessProfile.UserRole.EDITOR
    is_owner = user_business_profile.business_profile.owner == request.user
    
    if not is_editor and not is_owner:
        logger.warning(f"Permission denied for user {request.user.email} (role: {user_business_profile.role}) to access user management for {user_business_profile.business_profile.company_name}")
        messages.error(request, "You don't have permission to access user management")
        return redirect('home')
    
    logger.info(f"User {request.user.email} granted access to user management for {user_business_profile.business_profile.company_name} (is_editor: {is_editor}, is_owner: {is_owner})")
    
    business_profile = user_business_profile.business_profile
    
    # Get all users in the organization
    users_query = UserBusinessProfile.objects.filter(
        business_profile=business_profile
    ).select_related('user')
    
    # Filter by role if specified
    role_filter = request.GET.get('role')
    if role_filter and role_filter in [r[0] for r in UserBusinessProfile.UserRole.choices]:
        users_query = users_query.filter(role=role_filter)
        logger.debug(f"Filtering users by role: {role_filter}")
    
    # Search by name or email if specified
    search_query = request.GET.get('q')
    if search_query:
        users_query = users_query.filter(
            Q(user__first_name__icontains=search_query) | 
            Q(user__last_name__icontains=search_query) | 
            Q(user__email__icontains=search_query)
        )
    
    # Order by name
    users_query = users_query.order_by(
        'user__first_name',
        'user__last_name'
    )
    
    # Get pending invitations
    pending_invitations = CompanyInvitation.objects.filter(
        business_profile=business_profile,
        is_accepted=False
    ).exclude(
        expires_at__lt=timezone.now()
    ).order_by('-created_at')
    
    # Pagination
    page = request.GET.get('page', 1)
    paginator = Paginator(users_query, 10)  # Show 10 users per page
    
    try:
        users = paginator.page(page)
    except PageNotAnInteger:
        users = paginator.page(1)
    except EmptyPage:
        users = paginator.page(paginator.num_pages)
    
    context = {
        'users': users,
        'pending_invitations': pending_invitations,
        'role_filter': role_filter,
        'search_query': search_query,
        'user_roles': [(role, name) for role, name in UserBusinessProfile.UserRole.choices if role != UserBusinessProfile.UserRole.ADMIN],
        'is_editor': is_editor,
        'is_owner': is_owner,
        'business_profile': business_profile,
        'show_business_edit_buttons': is_owner,  # Business profile edit buttons
        'show_kyc_edit_buttons': is_owner,       # KYC edit buttons
        'show_personal_edit_buttons': is_owner,  # Personal info edit buttons
        'show_password_edit_buttons': is_owner,  # Password change buttons
    }
    
    # If this is an AJAX request, return only the table content
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return render(request, 'user_management/partials/users_table.html', context)
    
    return render(request, 'user_management/user_list.html', context)

@login_required(login_url='login')
def invite_user(request):
    """View for inviting a new user to the organization"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    # Get the active business profile from session
    active_profile_id = request.session.get('active_business_profile_id')
    logger.debug(f"invite_user: Active business profile ID from session: {active_profile_id}")
    
    if active_profile_id:
        try:
            user_business_profile = UserBusinessProfile.objects.select_related('business_profile').filter(
                id=active_profile_id,
                user=request.user
            ).first()
            
            if not user_business_profile:
                logger.warning(f"Active profile ID {active_profile_id} not found, falling back to first profile")
                # Clear invalid session data
                if 'active_business_profile_id' in request.session:
                    del request.session['active_business_profile_id']
                # Fall back to first profile
                user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
        except Exception as e:
            logger.error(f"Error retrieving business profile: {str(e)}")
            user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
    
    if not user_business_profile:
        logger.warning(f"invite_user: No business profile found for user {request.user.email}")
        return JsonResponse({'error': 'No business profile found'}, status=404)
    
    # Check if user has editor access or is the owner
    is_editor = user_business_profile.role == UserBusinessProfile.UserRole.EDITOR
    is_owner = user_business_profile.business_profile.owner == request.user
    
    if not is_editor and not is_owner:
        logger.warning(f"invite_user: Permission denied for user {request.user.email} (role: {user_business_profile.role}) in {user_business_profile.business_profile.company_name}")
        return JsonResponse({'error': 'Permission denied'}, status=403)
    
    logger.info(f"invite_user: {request.user.email} authorized to invite users to {user_business_profile.business_profile.company_name}")
    
    business_profile = user_business_profile.business_profile
    
    # Get data from request
    email = request.POST.get('email')
    role = request.POST.get('role', UserBusinessProfile.UserRole.VIEWER)
    
    if not email:
        return JsonResponse({'error': 'Email is required'}, status=400)
    
    # Validate role
    if role not in [r[0] for r in UserBusinessProfile.UserRole.choices]:
        return JsonResponse({'error': 'Invalid role'}, status=400)
    
    # Prevent assigning admin role
    if role == UserBusinessProfile.UserRole.ADMIN:
        return JsonResponse({'error': 'Cannot assign admin role'}, status=403)
    
    # Check if user already exists in the system
    existing_user = CustomUser.objects.filter(email=email).first()
    
    # Check if user is already in the organization
    if existing_user and UserBusinessProfile.objects.filter(user=existing_user, business_profile=business_profile).exists():
        return JsonResponse({'error': 'This email address is already associated with a user in your organization'}, status=400)
    
    # Check if there's already a pending invitation for this email
    existing_invitation = CompanyInvitation.objects.filter(
        business_profile=business_profile,
        email=email,
        is_accepted=False
    ).exclude(
        expires_at__lt=timezone.now()
    ).first()
    
    if existing_invitation:
        return JsonResponse({'error': 'There is already a pending invitation for this email'}, status=400)
    
    # Create invitation
    invitation = CompanyInvitation.objects.create(
        business_profile=business_profile,
        invited_by=request.user,
        email=email,
        token=uuid.uuid4(),
        expires_at=timezone.now() + timezone.timedelta(days=7),
        role=role  # Store role directly in the invitation model
    )
    
    logger.info(f"invite_user: Created invitation {invitation.id} for email {email} with role {role} in business {business_profile.company_name}")
    
    # Store role in session for later use when the user accepts the invitation
    request.session[f'invitation_role_{invitation.token}'] = role
    
    # Send invitation email
    invite_url = get_invitation_url(invitation.token)
    
    # Prepare theme colors for the template
    theme_context = {
        'theme': {
            'colors': {
                'primary': ThemeColors.PRIMARY,
                'primary_light': ThemeColors.PRIMARY_LIGHT,
                'primary_dark': ThemeColors.PRIMARY_DARK,
                'gray_text': ThemeColors.GRAY_TEXT,
                'gray_light': ThemeColors.GRAY_LIGHT,
                'gray_lighter': ThemeColors.GRAY_LIGHTER,
                'white': ThemeColors.WHITE,
                'border': ThemeColors.BORDER,
                'background': ThemeColors.BACKGROUND,
            }
        }
    }
    
    context = {
        'company_name': business_profile.company_name,
        'invited_by': request.user.get_full_name() or request.user.email,
        'invite_url': invite_url,
        'role': dict(UserBusinessProfile.UserRole.choices)[role],
        **theme_context  # Include theme colors
    }
    
    email_body = render_to_string('emails/company_invitation.html', context)
    
    send_mail(
        subject=f'Invitation to join {business_profile.company_name}',
        message=email_body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[email],
        html_message=email_body
    )
    
    return JsonResponse({
        'message': 'Invitation sent successfully',
        'invitation': {
            'id': str(invitation.id),
            'email': invitation.email,
            'created_at': invitation.created_at.isoformat(),
            'expires_at': invitation.expires_at.isoformat()
        }
    })

@login_required(login_url='login')
def cancel_invitation(request, invitation_id):
    """View for canceling a pending invitation"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    # Get the active business profile from session
    active_profile_id = request.session.get('active_business_profile_id')
    logger.debug(f"cancel_invitation: Active business profile ID from session: {active_profile_id}")
    
    if active_profile_id:
        try:
            user_business_profile = UserBusinessProfile.objects.select_related('business_profile').filter(
                id=active_profile_id,
                user=request.user
            ).first()
            
            if not user_business_profile:
                logger.warning(f"Active profile ID {active_profile_id} not found, falling back to first profile")
                # Clear invalid session data
                if 'active_business_profile_id' in request.session:
                    del request.session['active_business_profile_id']
                # Fall back to first profile
                user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
        except Exception as e:
            logger.error(f"Error retrieving business profile: {str(e)}")
            user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
    
    if not user_business_profile:
        logger.warning(f"cancel_invitation: No business profile found for user {request.user.email}")
        return JsonResponse({'error': 'No business profile found'}, status=404)
    
    # Check if user has editor access or is the owner
    is_editor = user_business_profile.role == UserBusinessProfile.UserRole.EDITOR
    is_owner = user_business_profile.business_profile.owner == request.user
    
    if not is_editor and not is_owner:
        logger.warning(f"cancel_invitation: Permission denied for user {request.user.email} (role: {user_business_profile.role}) in {user_business_profile.business_profile.company_name}")
        return JsonResponse({'error': 'Permission denied'}, status=403)
    
    logger.info(f"cancel_invitation: {request.user.email} authorized to cancel invitation {invitation_id}")
    
    business_profile = user_business_profile.business_profile
    
    # Get invitation
    invitation = get_object_or_404(
        CompanyInvitation,
        id=invitation_id,
        business_profile=business_profile,
        is_accepted=False
    )
    
    logger.info(f"cancel_invitation: Found invitation {invitation_id} for email {invitation.email} in business {business_profile.company_name}")

    # Delete invitation
    invitation.delete()
    logger.info(f"cancel_invitation: Successfully deleted invitation {invitation_id}")
    
    return JsonResponse({'message': 'Invitation canceled successfully'})

@login_required(login_url='login')
def update_user_role(request, user_id):
    """View for updating a user's role"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    # Get the active business profile from session
    active_profile_id = request.session.get('active_business_profile_id')
    logger.debug(f"update_user_role: Active business profile ID from session: {active_profile_id}, user_id to update: {user_id}")
    
    if active_profile_id:
        try:
            user_business_profile = UserBusinessProfile.objects.select_related('business_profile').filter(
                id=active_profile_id,
                user=request.user
            ).first()
            
            if not user_business_profile:
                logger.warning(f"Active profile ID {active_profile_id} not found, falling back to first profile")
                # Clear invalid session data
                if 'active_business_profile_id' in request.session:
                    del request.session['active_business_profile_id']
                # Fall back to first profile
                user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
        except Exception as e:
            logger.error(f"Error retrieving business profile: {str(e)}")
            user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
    
    if not user_business_profile:
        logger.warning(f"update_user_role: No business profile found for user {request.user.email}")
        return JsonResponse({'error': 'No business profile found'}, status=404)
    
    # Check if user has editor access or is the owner
    is_editor = user_business_profile.role == UserBusinessProfile.UserRole.EDITOR
    is_owner = user_business_profile.business_profile.owner == request.user
    
    if not is_editor and not is_owner:
        logger.warning(f"update_user_role: Permission denied for user {request.user.email} (role: {user_business_profile.role}) in {user_business_profile.business_profile.company_name}")
        return JsonResponse({'error': 'Permission denied'}, status=403)
    
    logger.info(f"update_user_role: {request.user.email} authorized to update user {user_id} role in {user_business_profile.business_profile.company_name}")
    
    business_profile = user_business_profile.business_profile
    
    # Get target user's business profile
    target_user_profile = get_object_or_404(
        UserBusinessProfile,
        user_id=user_id,
        business_profile=business_profile
    )
    
    logger.info(f"update_user_role: Found user profile for user_id {user_id} with current role {target_user_profile.role}")

    # Don't allow changing own role
    if target_user_profile.user_id == request.user.id:
        logger.warning(f"update_user_role: User {request.user.email} attempted to change their own role")
        return JsonResponse({'error': 'You cannot change your own role'}, status=400)

    # Don't allow changing owner's role
    if target_user_profile.user == business_profile.owner:
        logger.warning(f"update_user_role: User {request.user.email} attempted to change the owner's role")
        return JsonResponse({'error': 'You cannot change the organization owner\'s role'}, status=403)

    # Get data from request
    new_role = request.POST.get('role')
    logger.info(f"update_user_role: Updating user {user_id} role from {target_user_profile.role} to {new_role}")
    
    if not new_role:
        return JsonResponse({'error': 'Role is required'}, status=400)
    
    # Validate role
    if new_role not in [r[0] for r in UserBusinessProfile.UserRole.choices]:
        return JsonResponse({'error': 'Invalid role'}, status=400)
    
    # Prevent assigning admin role
    if new_role == UserBusinessProfile.UserRole.ADMIN:
        return JsonResponse({'error': 'Cannot assign admin role'}, status=403)
    
    # Update role
    target_user_profile.role = new_role
    target_user_profile.save()
    
    return JsonResponse({
        'message': 'User role updated successfully',
        'user': {
            'id': target_user_profile.user_id,
            'role': target_user_profile.role
        }
    })

@login_required(login_url='login')
def deactivate_user(request, user_id):
    """View for deactivating a user"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    # Get the active business profile from session
    active_profile_id = request.session.get('active_business_profile_id')
    logger.debug(f"deactivate_user: Active business profile ID from session: {active_profile_id}, user_id to deactivate: {user_id}")
    
    if active_profile_id:
        try:
            user_business_profile = UserBusinessProfile.objects.select_related('business_profile').filter(
                id=active_profile_id,
                user=request.user
            ).first()
            
            if not user_business_profile:
                logger.warning(f"Active profile ID {active_profile_id} not found, falling back to first profile")
                # Clear invalid session data
                if 'active_business_profile_id' in request.session:
                    del request.session['active_business_profile_id']
                # Fall back to first profile
                user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
        except Exception as e:
            logger.error(f"Error retrieving business profile: {str(e)}")
            user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
    
    if not user_business_profile:
        logger.warning(f"deactivate_user: No business profile found for user {request.user.email}")
        return JsonResponse({'error': 'No business profile found'}, status=404)
    
    # Check if user has editor access or is the owner
    is_editor = user_business_profile.role == UserBusinessProfile.UserRole.EDITOR
    is_owner = user_business_profile.business_profile.owner == request.user
    
    if not is_editor and not is_owner:
        logger.warning(f"deactivate_user: Permission denied for user {request.user.email} (role: {user_business_profile.role}) in {user_business_profile.business_profile.company_name}")
        return JsonResponse({'error': 'Permission denied'}, status=403)
    
    logger.info(f"deactivate_user: {request.user.email} authorized to deactivate user {user_id} in {user_business_profile.business_profile.company_name}")
    
    business_profile = user_business_profile.business_profile
    
    # Get target user's business profile
    target_user_profile = get_object_or_404(
        UserBusinessProfile.objects.select_related('user'),
        user_id=user_id,
        business_profile=business_profile
    )
    
    logger.info(f"deactivate_user: Found user profile for user_id {user_id} with email {target_user_profile.user.email} and role {target_user_profile.role}")
    
    # Don't allow deactivating self
    if target_user_profile.user_id == request.user.id:
        return JsonResponse({'error': 'You cannot deactivate yourself'}, status=400)
    
    # Don't allow deactivating the owner
    if target_user_profile.user == business_profile.owner:
        return JsonResponse({'error': 'You cannot deactivate the organization owner'}, status=403)
    
    # Get the user object
    user = target_user_profile.user
    
    # Remove from organization
    target_user_profile.delete()
    
    # If user is not part of any other organization, deactivate their account
    if not user.user_business_profiles.exists():
        user.is_active = False
        user.save(update_fields=['is_active'])
        logger.info(f"deactivate_user: User {user.email} completely deactivated as they're not part of any organization")
    else:
        logger.info(f"deactivate_user: User {user.email} removed from organization {business_profile.company_name} but still active in other organizations")
    
    return JsonResponse({
        'message': 'User removed from organization successfully',
        'user': {
            'id': user.id,
            'is_active': user.is_active
        }
    })

@login_required(login_url='login')
def resend_invitation(request, invitation_id):
    """View for resending a pending invitation"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    # Get the active business profile from session
    active_profile_id = request.session.get('active_business_profile_id')
    logger.debug(f"resend_invitation: Active business profile ID from session: {active_profile_id}, invitation_id: {invitation_id}")
    
    if active_profile_id:
        try:
            user_business_profile = UserBusinessProfile.objects.select_related('business_profile').filter(
                id=active_profile_id,
                user=request.user
            ).first()
            
            if not user_business_profile:
                logger.warning(f"Active profile ID {active_profile_id} not found, falling back to first profile")
                # Clear invalid session data
                if 'active_business_profile_id' in request.session:
                    del request.session['active_business_profile_id']
                # Fall back to first profile
                user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
        except Exception as e:
            logger.error(f"Error retrieving business profile: {str(e)}")
            user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
    
    if not user_business_profile:
        logger.warning(f"resend_invitation: No business profile found for user {request.user.email}")
        return JsonResponse({'error': 'No business profile found'}, status=404)
    
    # Check if user has editor access or is the owner
    is_editor = user_business_profile.role == UserBusinessProfile.UserRole.EDITOR
    is_owner = user_business_profile.business_profile.owner == request.user
    
    if not is_editor and not is_owner:
        logger.warning(f"resend_invitation: Permission denied for user {request.user.email} (role: {user_business_profile.role}) in {user_business_profile.business_profile.company_name}")
        return JsonResponse({'error': 'Permission denied'}, status=403)
    
    logger.info(f"resend_invitation: {request.user.email} authorized to resend invitation {invitation_id} in {user_business_profile.business_profile.company_name}")
    
    business_profile = user_business_profile.business_profile
    
    # Get invitation
    invitation = get_object_or_404(
        CompanyInvitation,
        id=invitation_id,
        business_profile=business_profile,
        is_accepted=False
    )
    
    logger.info(f"resend_invitation: Found invitation {invitation_id} for email {invitation.email} in business {business_profile.company_name}")
    
    # Update expiration date
    invitation.expires_at = timezone.now() + timezone.timedelta(days=7)
    invitation.save()
    
    # Get role from the invitation model or use the default VIEWER role
    role = invitation.role or UserBusinessProfile.UserRole.VIEWER
    
    # Update role in session for consistency
    request.session[f'invitation_role_{invitation.token}'] = role
    
    # Send invitation email
    invite_url = get_invitation_url(invitation.token)
    
    # Prepare theme colors for the template
    theme_context = {
        'theme': {
            'colors': {
                'primary': ThemeColors.PRIMARY,
                'primary_light': ThemeColors.PRIMARY_LIGHT,
                'primary_dark': ThemeColors.PRIMARY_DARK,
                'gray_text': ThemeColors.GRAY_TEXT,
                'gray_light': ThemeColors.GRAY_LIGHT,
                'gray_lighter': ThemeColors.GRAY_LIGHTER,
                'white': ThemeColors.WHITE,
                'border': ThemeColors.BORDER,
                'background': ThemeColors.BACKGROUND,
            }
        }
    }
    
    context = {
        'company_name': business_profile.company_name,
        'invited_by': request.user.get_full_name() or request.user.email,
        'invite_url': invite_url,
        'role': dict(UserBusinessProfile.UserRole.choices)[role],
        **theme_context  # Include theme colors
    }
    
    email_body = render_to_string('emails/company_invitation.html', context)
    
    send_mail(
        subject=f'Invitation to join {business_profile.company_name}',
        message=email_body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[invitation.email],
        html_message=email_body
    )
    
    return JsonResponse({'message': 'Invitation resent successfully'})

@login_required(login_url='login')
def profile_view(request):
    """View user profile information"""
    # Get the active business profile from session
    active_profile_id = request.session.get('active_business_profile_id')
    logger.debug(f"profile_view: Active business profile ID from session: {active_profile_id}")
    
    if active_profile_id:
        try:
            user_business_profile = UserBusinessProfile.objects.select_related('business_profile').filter(
                id=active_profile_id,
                user=request.user
            ).first()
            
            if not user_business_profile:
                logger.warning(f"Active profile ID {active_profile_id} not found for user {request.user.email}, falling back to first profile")
                # Clear invalid session data
                if 'active_business_profile_id' in request.session:
                    del request.session['active_business_profile_id']
                # Fall back to first profile
                user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
        except Exception as e:
            logger.error(f"Error retrieving business profile: {str(e)}")
            user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
    else:
        # Fall back to first profile if no active profile is set
        logger.info(f"No active business profile set for user {request.user.email}, using first profile")
        user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
    
    if not user_business_profile or not user_business_profile.business_profile:
        logger.warning(f"profile_view: No business profile found for user {request.user.email}")
        messages.error(request, "No business profile found")
        return redirect('home')
    
    business_profile = user_business_profile.business_profile
    
    # Check if user is the owner of the business profile
    is_owner = business_profile.owner == request.user
    
    if not is_owner:
        logger.warning(f"profile_view: Permission denied for user {request.user.email} (not owner) to view profile for {business_profile.company_name}")
        messages.error(request, "You don't have permission to view profile information")
        return redirect('home')
    
    logger.info(f"profile_view: User {request.user.email} granted access to view profile for {business_profile.company_name}")
    
    # Check if user has completed KYC
    has_kyc = request.user.has_completed_kyc
    
    context = {
        'business_profile': business_profile,
        'has_kyc': has_kyc,
        'completion_percentage': request.user.profile_completion_percentage
    }
    
    # Get KYC info if available
    if has_kyc:
        try:
            kyc_profile = KYC_AML.objects.filter(business_profile=business_profile).first()
            invoice = Invoice.objects.filter(kyc_id=kyc_profile).first()
            shareholders = Shareholders.objects.filter(kyc_id=kyc_profile).all()
            
            context.update({
                'kyc_profile': kyc_profile,
                'invoice': invoice,
                'shareholders': shareholders
            })
        except Exception as e:
            logger.error(f"Error retrieving KYC data: {str(e)}")
    
    return render(request, 'user_management/profile.html', context)

@login_required(login_url='login')
def update_profile(request):
    """Page with options to update different parts of the profile"""
    # Get the active business profile from session
    active_profile_id = request.session.get('active_business_profile_id')
    logger.debug(f"update_profile: Active business profile ID from session: {active_profile_id}")
    
    if active_profile_id:
        try:
            user_business_profile = UserBusinessProfile.objects.select_related('business_profile').filter(
                id=active_profile_id,
                user=request.user
            ).first()
            
            if not user_business_profile:
                logger.warning(f"Active profile ID {active_profile_id} not found for user {request.user.email}, falling back to first profile")
                # Clear invalid session data
                if 'active_business_profile_id' in request.session:
                    del request.session['active_business_profile_id']
                # Fall back to first profile
                user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
        except Exception as e:
            logger.error(f"Error retrieving business profile: {str(e)}")
            user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
    else:
        # Fall back to first profile if no active profile is set
        logger.info(f"No active business profile set for user {request.user.email}, using first profile")
        user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
    
    if not user_business_profile or not user_business_profile.business_profile:
        logger.warning(f"update_profile: No business profile found for user {request.user.email}")
        messages.error(request, "No business profile found")
        return redirect('home')
    
    business_profile = user_business_profile.business_profile
    
    # Check if user is the owner of the business profile
    is_owner = business_profile.owner == request.user
    
    if not is_owner:
        logger.warning(f"update_profile: Permission denied for user {request.user.email} (not owner) to update profile for {business_profile.company_name}")
        messages.error(request, "You don't have permission to update profile information")
        return redirect('home')
    
    logger.info(f"update_profile: User {request.user.email} granted access to update profile for {business_profile.company_name}")
    
    context = {
        'business_profile': business_profile,
        'has_kyc': request.user.has_completed_kyc,
        'completion_percentage': request.user.profile_completion_percentage
    }
    
    return render(request, 'user_management/update_profile.html', context)

@login_required(login_url='login')
def update_business_profile(request):
    """Update business profile information (step 1)"""
    # Get the active business profile from session
    active_profile_id = request.session.get('active_business_profile_id')
    
    if active_profile_id:
        try:
            user_business_profile = UserBusinessProfile.objects.select_related('business_profile').filter(
                id=active_profile_id,
                user=request.user
            ).first()
            
            if not user_business_profile:
                # Clear invalid session data
                if 'active_business_profile_id' in request.session:
                    del request.session['active_business_profile_id']
                # Fall back to first profile
                user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
        except Exception as e:
            logger.error(f"Error retrieving business profile: {str(e)}")
            user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
    else:
        # Fall back to first profile if no active profile is set
        user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
    
    if not user_business_profile or not user_business_profile.business_profile:
        messages.error(request, "No business profile found")
        return redirect('home')
    
    business_profile = user_business_profile.business_profile
    
    # Check if user is the owner of the business profile
    is_owner = business_profile.owner == request.user
    
    if not is_owner:
        logger.warning(f"update_business_profile: Permission denied for user {request.user.email} (not owner) to update {business_profile.company_name}")
        messages.error(request, "You don't have permission to update this business profile")
        return redirect('home')
    
    logger.info(f"update_business_profile: User {request.user.email} granted access to update business profile for {business_profile.company_name}")
    
    if request.method == 'POST':
        # Extract form data
        company_name = request.POST.get('company_name')
        address = request.POST.get('address')
        website = request.POST.get('website')
        business_segment = request.POST.get('business_segment')
        countries_operated = request.POST.get('countries_operated')
        team_size = request.POST.get('team_size')
        founded_date = request.POST.get('founded_date')
        # current_stage field removed as it's redundant with business_segment
        
        # Basic validation
        if not all([company_name, address, website, business_segment, countries_operated, 
                   team_size, founded_date]):
            messages.error(request, 'All fields are required.')
        else:
            try:
                # Update the business profile
                business_profile.company_name = company_name
                business_profile.address = address
                business_profile.website = website
                business_profile.business_segment = business_segment
                business_profile.countries_operated = countries_operated
                business_profile.team_size = int(team_size)
                # business_profile.current_stage = current_stage - Removed
                business_profile.save()
                
                messages.success(request, 'Business profile updated successfully!')
                return redirect('profile_view')
                
            except Exception as e:
                logger.error(f"Error updating business profile: {str(e)}")
                messages.error(request, f'An error occurred: {str(e)}')
    
    # Pre-populate form with existing data
    context = {
        'business_profile': business_profile,
        'valid_types': {
            'investor': BusinessProfile.UserProfileType.INVESTOR.value,
            'startup': BusinessProfile.UserProfileType.STARTUP.value
        }
    }
    
    return render(request, 'user_management/update_business_profile.html', context)

@login_required(login_url='login')
def update_kyc(request):
    """Update or complete KYC/AML information (step 3)"""
    # Get the active business profile from session
    active_profile_id = request.session.get('active_business_profile_id')
    logger.debug(f"update_kyc: Active business profile ID from session: {active_profile_id}")
    
    if active_profile_id:
        try:
            user_business_profile = UserBusinessProfile.objects.select_related('business_profile').filter(
                id=active_profile_id,
                user=request.user
            ).first()
            
            if not user_business_profile:
                logger.warning(f"Active profile ID {active_profile_id} not found for user {request.user.email}, falling back to first profile")
                # Clear invalid session data
                if 'active_business_profile_id' in request.session:
                    del request.session['active_business_profile_id']
                # Fall back to first profile
                user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
        except Exception as e:
            logger.error(f"Error retrieving business profile: {str(e)}")
            user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
    else:
        # Fall back to first profile if no active profile is set
        logger.info(f"No active business profile set for user {request.user.email}, using first profile")
        user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
    
    if not user_business_profile or not user_business_profile.business_profile:
        logger.warning(f"update_kyc: No business profile found for user {request.user.email}")
        messages.error(request, "No business profile found")
        return redirect('home')
    
    business_profile = user_business_profile.business_profile
    
    # Check if user is the owner of the business profile
    is_owner = business_profile.owner == request.user
    
    if not is_owner:
        logger.warning(f"update_kyc: Permission denied for user {request.user.email} (not owner) to update KYC for {business_profile.company_name}")
        messages.error(request, "You don't have permission to update KYC information")
        return redirect('home')
    
    logger.info(f"update_kyc: User {request.user.email} granted access to update KYC for {business_profile.company_name}")
    
    # Reuse the existing onboarding step three view but in update mode
    return onboarding_step_three(request) 