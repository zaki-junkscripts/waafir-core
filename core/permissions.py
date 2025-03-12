from django.core.exceptions import PermissionDenied
from .models import UserBusinessProfile, BusinessProfile
from rest_framework import permissions

def is_system_admin(user):
    """Check if user has system-wide admin privileges"""
    return user.is_superuser

def is_business_owner(user, business_profile):
    """Check if user is the owner of a specific business profile"""
    return user.user_business_profiles.filter(
        business_profile=business_profile,
        role=UserBusinessProfile.UserRole.OWNER
    ).exists()

def is_business_admin(user, business_profile):
    """Check if user is an admin of a specific business profile"""
    return user.user_business_profiles.filter(
        business_profile=business_profile,
        role=UserBusinessProfile.UserRole.ADMIN
    ).exists()

def can_manage_system_users(user):
    """Only system admin can manage users at system level"""
    return user.is_superuser

def can_manage_business_team(user, business_profile):
    """Business owners and admins can manage their team"""
    return (is_business_owner(user, business_profile) or 
            is_business_admin(user, business_profile))

def can_access_admin_panel(user):
    """Only superuser can access Django admin panel"""
    return user.is_superuser

def can_invite_team_members(user, business_profile):
    """Business owners and admins can invite team members"""
    return can_manage_business_team(user, business_profile)

def can_view_business_documents(user, business_profile):
    """Any team member can view business documents"""
    return user.user_business_profiles.filter(
        business_profile=business_profile
    ).exists()

def can_edit_business_profile(user, business_profile):
    """Only business owner can edit core business profile details"""
    return is_business_owner(user, business_profile)

# Example usage in a view
def manage_team_view(request, business_profile_id):
    business_profile = BusinessProfile.objects.get(id=business_profile_id)
    
    # First check if user has system admin privileges
    if request.user.is_superuser:
        return True  # System admin can manage any team
    
    # Then check business-specific permissions
    if not can_manage_business_team(request.user, business_profile):
        raise PermissionDenied("You don't have permission to manage this team")
    
    # Continue with team management logic...

class IsStartupOwner(permissions.BasePermission):
    """
    Custom permission to only allow owners of a startup to manage its transactions.
    """
    def has_permission(self, request, view):
        # Allow read operations for authenticated users
        if request.method in permissions.SAFE_METHODS:
            return request.user.is_authenticated
        
        # For write operations, check if user owns any startup
        return BusinessProfile.objects.filter(owner=request.user).exists()

    def has_object_permission(self, request, view, obj):
        # Check if the user is the owner of the startup associated with the transaction
        return obj.startup.owner == request.user 