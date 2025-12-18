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
from ..models import CustomUser, BusinessProfile, UserBusinessProfile, CompanyInvitation, KYC_AML, Shareholders, Invoice, Subscription
from ..utils.theme import ThemeColors
from .onboarding import onboarding_step_three
from core.utils.url_utils import get_invitation_url
from urllib.parse import urlparse
from core.utils.profile_utils import get_active_business_profile
import pycountry

# Set up logger
logger = logging.getLogger(__name__)

def isValidURL(url):
    """Validate URL format"""
    try:
        result = urlparse(url)
        return all([result.scheme, result.netloc])
    except Exception:
        return False

@login_required(login_url='login')
def user_list(request):
    """View for listing users in the organization"""
    # Get the active business profile from session instead of first one
    active_profile_id = request.session.get('active_business_profile_id')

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
                
        except Exception as e:
            logger.error(f"Error retrieving business profile: {str(e)}")
            # Fall back to first profile
            user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
    else:
        # Fall back to first profile if no active profile is set
        user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
        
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
    
    business_profile = user_business_profile.business_profile
    
    # Get all users in the organization
    users_query = UserBusinessProfile.objects.filter(
        business_profile=business_profile
    ).select_related('user')
    
    # Filter by role if specified
    role_filter = request.GET.get('role')
    show_pending_invites = (role_filter == 'pending')
    
    if role_filter and role_filter in [r[0] for r in UserBusinessProfile.UserRole.choices]:
        users_query = users_query.filter(role=role_filter)
        logger.debug(f"Filtering users by role: {role_filter}")
    elif show_pending_invites:
        # For pending invites, we'll show invitations instead of users
        users_query = UserBusinessProfile.objects.none()  # Empty queryset
    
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
    
    # Get user counts for stats cards
    all_users_in_org = UserBusinessProfile.objects.filter(business_profile=business_profile)
    total_users_count = all_users_in_org.count()
    owners_count = all_users_in_org.filter(role=UserBusinessProfile.UserRole.OWNER).count()
    editors_count = all_users_in_org.filter(role=UserBusinessProfile.UserRole.EDITOR).count()
    viewers_count = all_users_in_org.filter(role=UserBusinessProfile.UserRole.VIEWER).count()
    
    # Pagination
    page = request.GET.get('page', 1)
    paginator = Paginator(users_query, 10)  # Show 10 users per page
    
    try:
        users = paginator.page(page)
    except PageNotAnInteger:
        users = paginator.page(1)
    except EmptyPage:
        users = paginator.page(paginator.num_pages)
    
    # Prepare role options for dropdown component
    role_options = []
    for role, name in UserBusinessProfile.UserRole.choices:
        if role != UserBusinessProfile.UserRole.ADMIN and role != UserBusinessProfile.UserRole.OWNER:
            role_options.append({
                'value': role,
                'text': name,
                'icon': 'person' if role == 'viewer' else 'edit'
            })
    
    context = {
        'users': users,
        'pending_invitations': pending_invitations,
        'role_filter': role_filter,
        'search_query': search_query,
        'user_roles': [(role, name) for role, name in UserBusinessProfile.UserRole.choices if role != UserBusinessProfile.UserRole.ADMIN],
        'role_options': role_options,
        'is_editor': is_editor,
        'is_owner': is_owner,
        'business_profile': business_profile,
        'show_business_edit_buttons': is_owner,  # Business profile edit buttons
        'show_kyc_edit_buttons': is_owner,       # KYC edit buttons
        'show_personal_edit_buttons': is_owner,  # Personal info edit buttons
        'show_password_edit_buttons': is_owner,  # Password change buttons
        # User counts for stats cards
        'total_users_count': total_users_count,
        'owners_count': owners_count,
        'editors_count': editors_count,
        'viewers_count': viewers_count,
        'show_pending_invites': show_pending_invites,
    }
    
    # If this is an AJAX request, return only the table content
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return render(request, 'user_management/partials/users_table.html', context)
    
    return render(request, 'user_management/user_list.html', context)

@login_required(login_url='login')
def invite_user(request):
    """View for inviting a new user to the organization"""
    try:
        if request.method != 'POST':
            return JsonResponse({'error': 'Method not allowed'}, status=405)
        
        # Get the active business profile from session
        active_profile_id = request.session.get('active_business_profile_id')
        logger.debug(f"invite_user: Active business profile ID from session: {active_profile_id}")
        
        user_business_profile = None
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
        else:
            # No active profile ID in session, fall back to first profile
            user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
        
        if not user_business_profile:
            logger.warning(f"invite_user: No business profile found for user {request.user.email}")
            return JsonResponse({'error': 'No business profile found'}, status=404)
        
        # Check if user has editor access, admin access, or is the owner
        is_editor = user_business_profile.role == UserBusinessProfile.UserRole.EDITOR
        is_admin = user_business_profile.role == UserBusinessProfile.UserRole.ADMIN
        is_owner = user_business_profile.business_profile.owner == request.user
        
        if not is_editor and not is_admin and not is_owner:
            logger.warning(f"invite_user: Permission denied for user {request.user.email} (role: {user_business_profile.role}) in {user_business_profile.business_profile.company_name}")
            return JsonResponse({'error': 'Permission denied'}, status=403)
        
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
        
        # Check subscription limits before inviting user (skip for investor profiles)
        if not business_profile.is_investor():
            try:
                subscription = business_profile.subscription
                
                # Check user limit
                can_add, message = subscription.can_add_user()
                if not can_add:
                    return JsonResponse({'error': message}, status=403)
            except Subscription.DoesNotExist:
                return JsonResponse({'error': 'No active subscription found. Please subscribe to invite users.'}, status=403)
        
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
            'success': True,
            'message': 'Invitation sent successfully',
            'invitation': {
                'id': str(invitation.id),
                'email': invitation.email,
                'created_at': invitation.created_at.isoformat(),
                'expires_at': invitation.expires_at.isoformat()
            }
        })
    except Exception as e:
        logger.exception(f"Error in invite_user: {str(e)}")
        return JsonResponse({'error': f'An error occurred while sending the invitation: {str(e)}'}, status=500)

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
    
    business_profile = user_business_profile.business_profile
    
    # Get invitation
    invitation = get_object_or_404(
        CompanyInvitation,
        id=invitation_id,
        business_profile=business_profile,
        is_accepted=False
    )
    
    # Delete invitation
    invitation.delete()
    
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
    
    business_profile = user_business_profile.business_profile
    
    # Get target user's business profile
    target_user_profile = get_object_or_404(
        UserBusinessProfile,
        user_id=user_id,
        business_profile=business_profile
    )
    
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
    
    business_profile = user_business_profile.business_profile
    
    # Get target user's business profile
    target_user_profile = get_object_or_404(
        UserBusinessProfile.objects.select_related('user'),
        user_id=user_id,
        business_profile=business_profile
    )
    
    # Don't allow deactivating self
    if target_user_profile.user_id == request.user.id:
        return JsonResponse({'error': 'You cannot deactivate yourself'}, status=400)
    
    # Don't allow deactivating the owner
    if target_user_profile.user == business_profile.owner:
        return JsonResponse({'error': 'You cannot deactivate the organization owner'}, status=403)
    
    # Don't allow editors to deactivate users with owner role
    if is_editor and target_user_profile.role == UserBusinessProfile.UserRole.OWNER:
        logger.warning(f"deactivate_user: Editor {request.user.email} attempted to deactivate a user with owner role")
        return JsonResponse({'error': 'Editors cannot deactivate users with owner role'}, status=403)
    
    # Get the user object
    user = target_user_profile.user
    
    # Remove from organization
    target_user_profile.delete()
    
    # If user is not part of any other organization, deactivate their account
    # Note: UserActiveMiddleware will automatically logout the user on their next request
    if not user.user_business_profiles.exists():
        user.is_active = False
        user.save(update_fields=['is_active'])
    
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
    
    business_profile = user_business_profile.business_profile
    
    # Get invitation
    invitation = get_object_or_404(
        CompanyInvitation,
        id=invitation_id,
        business_profile=business_profile,
        is_accepted=False
    )
    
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
    # Get all business profiles for the user
    all_user_business_profiles = request.user.user_business_profiles.select_related('business_profile').all()
    
    if not all_user_business_profiles.exists():
        logger.warning(f"profile_view: No business profile found for user {request.user.email}")
        messages.error(request, "No business profile found")
        return redirect('home')
    
    # Find the profile where user is the owner
    owner_user_bp = None
    other_user_bps = []
    
    for user_bp in all_user_business_profiles:
        if user_bp.business_profile and user_bp.business_profile.owner == request.user:
            owner_user_bp = user_bp
        elif user_bp.business_profile:
            other_user_bps.append(user_bp)
    
    # If no owner profile found, use the first profile as fallback
    if not owner_user_bp:
        logger.warning(f"profile_view: No owner profile found for user {request.user.email}, using first profile")
        owner_user_bp = all_user_business_profiles.first()
        # Remove the fallback profile from other_user_bps to avoid duplicates
        if owner_user_bp in other_user_bps:
            other_user_bps.remove(owner_user_bp)
    
    # Extract business profiles for context
    owner_profile = owner_user_bp.business_profile if owner_user_bp else None
    other_profiles = [user_bp.business_profile for user_bp in other_user_bps]
    
    # Get the active business profile from session
    user_business_profile = get_active_business_profile(request)
    
    # If no active profile, fallback to first profile
    if not user_business_profile:
        user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
    
    # Use active profile for displaying business profile data (not owner profile)
    active_profile = user_business_profile.business_profile if user_business_profile else None
    active_user_bp = user_business_profile
    
    # Check if user has completed KYC for the active business profile
    has_kyc = (
        user_business_profile and 
        request.user.has_completed_kyc_for_business_profile(user_business_profile.business_profile)
    ) if user_business_profile else False
    
    kyc_required = user_business_profile and user_business_profile.business_profile.requires_kyc if user_business_profile else True
    
    # Only show KYC banner if user is owner of the active business profile and KYC is required
    show_kyc_banner = (
        user_business_profile and
        user_business_profile.role == 'owner' and
        user_business_profile.business_profile.requires_kyc and
        not has_kyc
    )
    
    # Check if user can edit business profile (only owners can edit)
    can_edit_business_profile = (
        user_business_profile and
        user_business_profile.business_profile and
        user_business_profile.business_profile.owner == request.user
    )
    
    # Get dropdown options for business profile modal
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
    
    # Prepare all user business profiles for organization cards (including owner)
    all_user_bps_for_display = []
    if owner_user_bp:
        all_user_bps_for_display.append(owner_user_bp)
    all_user_bps_for_display.extend(other_user_bps)
    
    context = {
        'user': request.user,               # User object for personal data updates
        'business_profile': active_profile,  # The active profile (not owner profile)
        'active_user_bp': active_user_bp,    # Active UserBusinessProfile for role access
        'owner_user_bp': owner_user_bp,     # Owner UserBusinessProfile for role access
        'owner_profile': owner_profile,     # Owner profile (for reference)
        'other_profiles': other_profiles,   # Other profiles user is a member of
        'other_user_bps': other_user_bps,   # Other UserBusinessProfile objects for role access
        'all_user_bps': all_user_bps_for_display,  # All user business profiles for organization cards
        'active_profile_id': active_user_bp.id if active_user_bp else None,  # ID of active profile for highlighting
        'has_kyc': has_kyc,
        'kyc_required': kyc_required,       # Global KYC requirement setting
        'show_kyc_banner': show_kyc_banner, # Whether to show KYC banner
        'can_edit_business_profile': can_edit_business_profile,  # Whether user can edit business profile (only owners)
        'completion_percentage': (
            request.user.get_profile_completion_percentage_for_business_profile(user_business_profile.business_profile)
            if user_business_profile else 0
        ),
        'business_stage_options': business_stage_options,
        'countries': countries
    }
    
    # Get KYC info if available (for active profile) and only if KYC is required
    if kyc_required and has_kyc and active_profile:
        try:
            kyc_profile = KYC_AML.objects.filter(business_profile=active_profile).first()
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
    
    if request.method == 'POST':
        # Extract form data
        company_name = request.POST.get('company_name', '').strip()
        address = request.POST.get('address', '').strip()
        website = request.POST.get('website', '').strip()
        business_segment = request.POST.get('business_segment', '').strip()
        countries_operated = request.POST.get('countries_operated', '').strip()
        team_size = request.POST.get('team_size', '').strip()
        founded_date = request.POST.get('founded_date', '').strip()
        
        # Dictionary to collect field-specific errors
        errors = {}
        
        # Validate required fields
        if not company_name:
            errors['company_name'] = 'Company name is required.'
        
        if not website:
            errors['website'] = 'Company website is required.'
        elif not isValidURL(website):
            errors['website'] = 'Please enter a valid website URL.'
        
        if not address:
            errors['address'] = 'Company address is required.'
        
        if not business_segment:
            errors['business_segment'] = 'Business stage is required.'
        
        if not team_size:
            errors['team_size'] = 'Team size is required.'
        else:
            try:
                if int(team_size) <= 0:
                    errors['team_size'] = 'Team size must be greater than 0'
            except (TypeError, ValueError):
                errors['team_size'] = 'Team size must be a number'
        
        if not countries_operated:
            errors['countries_operated'] = 'Country of operation is required.'
        
        if not founded_date:
            errors['founded_date'] = 'Founded date is required.'
        
        # If there are validation errors, return them
        if errors:
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'success': False, 'errors': errors})
            for field, error in errors.items():
                messages.error(request, error)
        else:
            try:
                # Update the business profile
                business_profile.company_name = company_name
                business_profile.address = address
                business_profile.website = website
                business_profile.business_segment = business_segment
                business_profile.countries_operated = countries_operated
                business_profile.team_size = int(team_size)  # Convert to integer
                business_profile.founded_date = founded_date
                business_profile.save()
                
                success_msg = 'Business profile updated successfully!'
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return JsonResponse({'success': True, 'message': success_msg})
                
                messages.success(request, success_msg)
                return redirect('profile_view')
                
            except Exception as e:
                logger.error(f"Error updating business profile: {str(e)}")
                error_msg = f'An error occurred: {str(e)}'
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return JsonResponse({'success': False, 'error': error_msg})
                messages.error(request, error_msg)
    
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

    # Pre-populate form with existing data
    context = {
        'business_profile': business_profile,
        'valid_types': {
            'investor': BusinessProfile.UserProfileType.INVESTOR.value,
            'startup': BusinessProfile.UserProfileType.STARTUP.value
        },
        'business_stage_options': business_stage_options,
        'countries': countries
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
    
    # Handle AJAX request from modal
    if request.method == 'POST' and request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        try:
            # Extract form data
            registration_country_id = request.POST.get('registration_country_id', '').strip()
            registration_number = request.POST.get('registration_number', '').strip()
            registration_address = request.POST.get('registration_address', '').strip()
            invoice_contact_name = request.POST.get('invoice_contact_name', '').strip()
            invoice_contact_email = request.POST.get('invoice_contact_email', '').strip()
            invoice_contact_phone = request.POST.get('invoice_contact_phone', '').strip()
            
            # S3 keys for files (already uploaded via kyc-form-handler.js)
            registration_certificate = request.POST.get('registration_certificate', '').strip()
            group_structure_file = request.POST.get('group_structure_file', '').strip()
            shareholder_file = request.POST.get('shareholder_file', '').strip()
            
            # Validate required fields
            errors = {}
            if not registration_country_id:
                errors['registration_country_id'] = 'Registration country is required.'
            if not registration_number:
                errors['registration_number'] = 'Registration number is required.'
            if not registration_address:
                errors['registration_address'] = 'Registration address is required.'
            if not invoice_contact_name:
                errors['invoice_contact_name'] = 'Contact name is required.'
            if not invoice_contact_email:
                errors['invoice_contact_email'] = 'Contact email is required.'
            if not invoice_contact_phone:
                errors['invoice_contact_phone'] = 'Contact phone is required.'
            
            if errors:
                return JsonResponse({'success': False, 'errors': errors})
            
            # Get or create KYC profile
            kyc_profile, created = KYC_AML.objects.get_or_create(
                business_profile=business_profile,
                defaults={
                    'registration_country_id': registration_country_id,
                    'registration_number': registration_number,
                    'registration_address': registration_address,
                    'registration_certificate': registration_certificate or '',
                    'group_structure_file': group_structure_file or '',
                    'shareholder_file': shareholder_file or '',
                }
            )
            
            if not created:
                # Update existing KYC
                kyc_profile.registration_country_id = registration_country_id
                kyc_profile.registration_number = registration_number
                kyc_profile.registration_address = registration_address
                
                # Only update file keys if new ones are provided
                if registration_certificate:
                    kyc_profile.registration_certificate = registration_certificate
                if group_structure_file:
                    kyc_profile.group_structure_file = group_structure_file
                if shareholder_file:
                    kyc_profile.shareholder_file = shareholder_file
                    
                kyc_profile.save()
            
            # Get or create invoice
            invoice, inv_created = Invoice.objects.get_or_create(
                kyc_id=kyc_profile,
                defaults={
                    'contact_name': invoice_contact_name,
                    'contact_email': invoice_contact_email,
                    'contact_phone': invoice_contact_phone,
                }
            )
            
            if not inv_created:
                invoice.contact_name = invoice_contact_name
                invoice.contact_email = invoice_contact_email
                invoice.contact_phone = invoice_contact_phone
                invoice.save()
            
            # Handle shareholders (S3 keys already uploaded)
            shareholder_names = request.POST.getlist('shareholder_names[]')
            shareholder_phones = request.POST.getlist('shareholder_phones[]')
            shareholder_emails = request.POST.getlist('shareholder_emails[]')
            shareholder_pictures = request.POST.getlist('shareholder_pictures[]')
            shareholder_address_proofs = request.POST.getlist('shareholder_address_proofs[]')
            
            if shareholder_names:
                # Delete existing and create new
                Shareholders.objects.filter(kyc_id=kyc_profile).delete()
                
                for idx, (name, phone, email) in enumerate(zip(shareholder_names, shareholder_phones, shareholder_emails)):
                    if name and phone and email:
                        pic = shareholder_pictures[idx] if idx < len(shareholder_pictures) else ''
                        addr = shareholder_address_proofs[idx] if idx < len(shareholder_address_proofs) else ''
                        
                        Shareholders.objects.create(
                            kyc_id=kyc_profile,
                            shareholder_name=name,
                            shareholder_phone=phone,
                            shareholder_email=email,
                            shareholder_picture=pic,
                            shareholder_address_proof=addr
                        )
            
            logger.info(f"KYC/AML updated successfully for {business_profile.company_name}")
            return JsonResponse({'success': True, 'message': 'KYC/AML information updated successfully!'})
            
        except Exception as e:
            logger.error(f"Error updating KYC via AJAX: {str(e)}", exc_info=True)
            return JsonResponse({'success': False, 'error': f'An error occurred: {str(e)}'})
    
    # Reuse the existing onboarding step three view but in update mode
    return onboarding_step_three(request) 