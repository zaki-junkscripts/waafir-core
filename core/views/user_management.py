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

from ..models import CustomUser, BusinessProfile, UserBusinessProfile, CompanyInvitation
from ..utils.theme import ThemeColors

@login_required(login_url='login')
def user_list(request):
    """View for listing users in the organization"""
    # Get the user's business profile
    user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
    
    if not user_business_profile:
        return redirect('onboarding_step_one')
    
    # Check if user has editor access or is the owner
    if user_business_profile.role != UserBusinessProfile.UserRole.EDITOR and not user_business_profile.business_profile.owner == request.user:
        messages.error(request, "You don't have permission to access user management")
        return redirect('home')
    
    business_profile = user_business_profile.business_profile
    
    # Get all users in the organization
    users_query = UserBusinessProfile.objects.filter(
        business_profile=business_profile
    ).select_related('user')
    
    # Filter by role if specified
    role_filter = request.GET.get('role')
    if role_filter and role_filter in [r[0] for r in UserBusinessProfile.UserRole.choices]:
        users_query = users_query.filter(role=role_filter)
    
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
        'user_roles': UserBusinessProfile.UserRole.choices,
        'is_editor': user_business_profile.role == UserBusinessProfile.UserRole.EDITOR,
        'is_owner': user_business_profile.business_profile.owner == request.user,
        'business_profile': business_profile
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
    
    # Get the user's business profile
    user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
    
    if not user_business_profile:
        return JsonResponse({'error': 'No business profile found'}, status=404)
    
    # Check if user has editor access or is the owner
    if user_business_profile.role != UserBusinessProfile.UserRole.EDITOR and not user_business_profile.business_profile.owner == request.user:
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
    
    # Store role in session for later use when the user accepts the invitation
    request.session[f'invitation_role_{invitation.token}'] = role
    
    # Send invitation email
    invite_url = f"{settings.FRONTEND_URL}/register?token={invitation.token}"
    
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
    
    # Get the user's business profile
    user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
    
    if not user_business_profile:
        return JsonResponse({'error': 'No business profile found'}, status=404)
    
    # Check if user has editor access or is the owner
    if user_business_profile.role != UserBusinessProfile.UserRole.EDITOR and not user_business_profile.business_profile.owner == request.user:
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
    
    # Get the user's business profile
    user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
    
    if not user_business_profile:
        return JsonResponse({'error': 'No business profile found'}, status=404)
    
    # Check if user has editor access or is the owner
    if user_business_profile.role != UserBusinessProfile.UserRole.EDITOR and not user_business_profile.business_profile.owner == request.user:
        return JsonResponse({'error': 'Permission denied'}, status=403)
    
    business_profile = user_business_profile.business_profile
    
    # Get data from request
    new_role = request.POST.get('role')
    
    if not new_role:
        return JsonResponse({'error': 'Role is required'}, status=400)
    
    # Validate role
    if new_role not in [r[0] for r in UserBusinessProfile.UserRole.choices]:
        return JsonResponse({'error': 'Invalid role'}, status=400)
    
    # Get target user's business profile
    target_user_profile = get_object_or_404(
        UserBusinessProfile,
        user_id=user_id,
        business_profile=business_profile
    )
    
    # Don't allow changing own role
    if target_user_profile.user_id == request.user.id:
        return JsonResponse({'error': 'You cannot change your own role'}, status=400)
    
    # Don't allow changing owner's role
    if target_user_profile.user == business_profile.owner:
        return JsonResponse({'error': 'You cannot change the organization owner\'s role'}, status=403)
    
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
    
    # Get the user's business profile
    user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
    
    if not user_business_profile:
        return JsonResponse({'error': 'No business profile found'}, status=404)
    
    # Check if user has editor access or is the owner
    if user_business_profile.role != UserBusinessProfile.UserRole.EDITOR and not user_business_profile.business_profile.owner == request.user:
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
    
    # Get the user object
    user = target_user_profile.user
    
    # Remove from organization
    target_user_profile.delete()
    
    # If user is not part of any other organization, deactivate their account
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
    """View for resending an invitation"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    # Get the user's business profile
    user_business_profile = request.user.user_business_profiles.select_related('business_profile').first()
    
    if not user_business_profile:
        return JsonResponse({'error': 'No business profile found'}, status=404)
    
    # Check if user has editor access or is the owner
    if user_business_profile.role != UserBusinessProfile.UserRole.EDITOR and not user_business_profile.business_profile.owner == request.user:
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
    invite_url = f"{settings.FRONTEND_URL}/register?token={invitation.token}"
    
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