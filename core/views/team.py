from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from ..models import BusinessProfile, UserBusinessProfile, CustomUser
from ..permissions import (
    can_manage_business_team,
    is_system_admin,
    can_edit_business_profile
)
from django.core.exceptions import PermissionDenied

@login_required(login_url='login')
def team_management(request, business_profile_id):
    """View for managing team members of a business profile"""
    business_profile = get_object_or_404(BusinessProfile, id=business_profile_id)
    
    # Check permissions
    if not (is_system_admin(request.user) or can_manage_business_team(request.user, business_profile)):
        raise PermissionDenied("You don't have permission to manage this team")

    if request.method == 'POST':
        action = request.POST.get('action')
        member_id = request.POST.get('member_id')
        new_role = request.POST.get('role')

        if action == 'add_member':
            email = request.POST.get('email')
            try:
                user = CustomUser.objects.get(email=email)
                # Create new team member
                UserBusinessProfile.objects.create(
                    user=user,
                    business_profile=business_profile,
                    role=UserBusinessProfile.UserRole.VIEWER
                )
                messages.success(request, f'{email} added to the team')
            except CustomUser.DoesNotExist:
                messages.error(request, f'User with email {email} not found')

        elif action == 'change_role':
            if not can_edit_business_profile(request.user, business_profile):
                messages.error(request, "Only business owner can change roles")
                return redirect('team_management', business_profile_id=business_profile_id)

            try:
                member = UserBusinessProfile.objects.get(id=member_id)
                # Prevent changing owner's role
                if member.role == UserBusinessProfile.UserRole.OWNER:
                    messages.error(request, "Cannot change owner's role")
                else:
                    member.role = new_role
                    member.save()
                    messages.success(request, f"Updated {member.user.email}'s role")
            except UserBusinessProfile.DoesNotExist:
                messages.error(request, "Member not found")

        elif action == 'remove_member':
            if not can_edit_business_profile(request.user, business_profile):
                messages.error(request, "Only business owner can remove team members")
                return redirect('team_management', business_profile_id=business_profile_id)

            try:
                member = UserBusinessProfile.objects.get(id=member_id)
                # Prevent removing owner
                if member.role == UserBusinessProfile.UserRole.OWNER:
                    messages.error(request, "Cannot remove the owner")
                else:
                    member.delete()
                    messages.success(request, f"Removed {member.user.email} from team")
            except UserBusinessProfile.DoesNotExist:
                messages.error(request, "Member not found")

    # Get all team members
    team_members = UserBusinessProfile.objects.filter(
        business_profile=business_profile
    ).select_related('user')

    context = {
        'business_profile': business_profile,
        'team_members': team_members,
        'can_edit': can_edit_business_profile(request.user, business_profile),
        'roles': UserBusinessProfile.UserRole.choices
    }

    return render(request, 'team/management.html', context) 