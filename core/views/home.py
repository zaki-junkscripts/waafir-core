from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404
from django.http import HttpResponseRedirect, JsonResponse
from django.contrib import messages
from django.utils import timezone
from django.urls import reverse

from ..models import UserBusinessProfile, CompanyInvitation

@login_required(login_url='login')
def dashboard_view(request):
    """
    Main view that shows all business profiles a user belongs to
    and any pending invitations
    """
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
        # Get role from session or from the invitation model or default to viewer
        role = request.session.get(f'invitation_role_{invitation.token}', invitation.role or 'viewer')
        role_choices = dict(UserBusinessProfile.UserRole.choices)
        invitation.role_display = role_choices.get(role, 'Viewer')
    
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
    
@login_required(login_url='login')
def actual_dashboard_view(request):
    """
    The actual dashboard for a specific business profile
    """
    # Get active business profile from session
    active_profile_id = request.session.get('active_business_profile_id')
    
    if not active_profile_id:
        # If no active profile, redirect to profile selection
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
    
    # Your dashboard content logic here
    context = {
        'user_business_profile': user_business_profile,
        'business_profile': user_business_profile.business_profile
    }
    
    return render(request, 'dashboard.html', context)

@login_required(login_url='login')
def set_active_profile(request, profile_id):
    """Set the active business profile in session"""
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

@login_required(login_url='login')
def accept_invitation(request, invitation_id):
    """Accept a pending invitation"""
    if request.method != 'POST':
        return redirect('home')
    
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
    
    # Mark invitation as accepted
    invitation.is_accepted = True
    invitation.accepted_at = timezone.now()
    invitation.save()
    
    messages.success(
        request, 
        f"You have successfully joined {invitation.business_profile.company_name}"
    )
    
    # Set this as the active profile
    request.session['active_business_profile_id'] = str(
        UserBusinessProfile.objects.get(
            user=request.user,
            business_profile=invitation.business_profile
        ).id
    )
    
    return redirect('dashboard')

@login_required(login_url='login')
def reject_invitation(request, invitation_id):
    """Reject a pending invitation"""
    if request.method != 'POST':
        return redirect('home')
    
    # Find the invitation
    invitation = get_object_or_404(
        CompanyInvitation,
        id=invitation_id,
        email=request.user.email,
        is_accepted=False
    )
    
    # Delete the invitation
    invitation.delete()
    
    messages.info(request, f"Invitation from {invitation.business_profile.company_name} rejected")
    return redirect('home')

@login_required(login_url='login')
def get_invitation_notifications(request):
    """AJAX endpoint to get pending invitation notifications"""
    pending_invitations_count = CompanyInvitation.objects.filter(
        email=request.user.email,
        is_accepted=False,
        expires_at__gt=timezone.now()
    ).count()
    
    return JsonResponse({
        'pending_invitations_count': pending_invitations_count
    })

