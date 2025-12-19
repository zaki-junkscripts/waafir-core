import logging
from django.core.exceptions import PermissionDenied
from .models import UserBusinessProfile, BusinessProfile
from rest_framework import permissions
from rest_framework.permissions import BasePermission

logger = logging.getLogger(__name__)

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

def is_business_editor(user, business_profile):
    """Check if user has editor role in a specific business profile"""
    return user.user_business_profiles.filter(
        business_profile=business_profile,
        role=UserBusinessProfile.UserRole.EDITOR
    ).exists()

def is_business_viewer(user, business_profile):
    """Check if user has viewer role in a specific business profile"""
    return user.user_business_profiles.filter(
        business_profile=business_profile,
        role=UserBusinessProfile.UserRole.VIEWER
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

def can_modify_documents(user, business_profile):
    """Check if user can modify documents in dataroom (Owners, Admins, Editors)"""
    return (is_business_owner(user, business_profile) or 
            is_business_admin(user, business_profile) or
            is_business_editor(user, business_profile))

def can_manage_transaction_documents(user, business_profile):
    """Check if user can link/unlink documents in transactions (Owners, Admins, Editors)"""
    return (is_business_owner(user, business_profile) or 
            is_business_admin(user, business_profile) or
            is_business_editor(user, business_profile))

def can_modify_transaction_attributes(user, business_profile):
    """Check if user can modify transaction attributes (Owners, Admins, and Editors can modify, but Viewers cannot)"""
    is_owner = is_business_owner(user, business_profile)
    is_admin = is_business_admin(user, business_profile)
    is_editor = is_business_editor(user, business_profile)
    
    logger.debug(f"can_modify_transaction_attributes check for user {user.id}: owner={is_owner}, admin={is_admin}, editor={is_editor}")
    
    return (is_owner or is_admin or is_editor)

def can_view_dataroom_documents(user, business_profile):
    """
    Check if user can view documents in a dataroom.
    All users with any role in the business profile can view documents,
    except for users associated with investor-type business profiles.
    This includes owners, admins, editors, and viewers, but only of non-investor profiles.
    """
    # First check if user has a role in this business profile
    has_role = user.user_business_profiles.filter(
        business_profile=business_profile
    ).exists()
    
    if not has_role:
        return False
    
    # Check if the business profile is of type investor
    if business_profile.user_profile_type == BusinessProfile.UserProfileType.INVESTOR:
        return False
    
    # For non-investor business profiles, allow access
    return True

def is_investor(user, request=None):
    """
    Check if the user is an investor.
    An investor is a user who has a business profile with investor role.
    
    Args:
        user: The user to check
        request: Optional request object to get the active profile from session
    """
    if not user.is_authenticated:
        return False
        
    try:
        # Get the active business profile ID from session if request is provided
        active_profile_id = None
        if request and hasattr(request, 'session'):
            active_profile_id = request.session.get('active_business_profile_id')
        
        if active_profile_id:
            # Check for the specific active business profile
            try:
                user_business_profile = UserBusinessProfile.objects.select_related('business_profile').get(
                    id=active_profile_id, 
                    user=user
                )
                
                # Check if it's an INVESTOR type
                return (user_business_profile.business_profile and 
                        user_business_profile.business_profile.user_profile_type == BusinessProfile.UserProfileType.INVESTOR)
            except UserBusinessProfile.DoesNotExist:
                return False
        else:
            # If no active profile in session, fall back to checking first profile
            user_business_profile = user.user_business_profiles.select_related('business_profile').first()
            return user_business_profile and user_business_profile.business_profile and user_business_profile.business_profile.user_profile_type == BusinessProfile.UserProfileType.INVESTOR
            
    except Exception as e:
        logger.error(f"Error checking investor status: {e}")
        return False

def is_startup_owner_or_editor(user, request=None):
    """
    Check if the user is a startup owner or editor in their currently selected business profile.
    A startup owner/editor is a user who has a business profile with STARTUP type
    and has an OWNER or EDITOR role.
    
    Args:
        user: The user to check
        request: Optional request object to get the active profile from session
    """
    if not user.is_authenticated:
        return False
        
    try:
        # Get the active business profile ID from session if request is provided
        active_profile_id = None
        if request and hasattr(request, 'session'):
            active_profile_id = request.session.get('active_business_profile_id')
        
        if active_profile_id:
            # Check for the specific active business profile
            try:
                user_business_profile = UserBusinessProfile.objects.select_related('business_profile').get(
                    id=active_profile_id, 
                    user=user
                )
                
                # Check if it's a STARTUP and user has OWNER or EDITOR role
                return (user_business_profile.business_profile.user_profile_type == BusinessProfile.UserProfileType.STARTUP and 
                        user_business_profile.role in [UserBusinessProfile.UserRole.OWNER, UserBusinessProfile.UserRole.EDITOR])
            except UserBusinessProfile.DoesNotExist:
                return False
        else:
            # If no active profile in session, fall back to checking any profiles
            return user.user_business_profiles.filter(
                business_profile__user_profile_type=BusinessProfile.UserProfileType.STARTUP,
                role__in=[UserBusinessProfile.UserRole.OWNER, UserBusinessProfile.UserRole.EDITOR]
            ).exists()
            
    except Exception as e:
        logger.error(f"Error checking startup owner/editor status: {e}")
        return False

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

class IsStartupOwner(BasePermission):
    """Allows access only to startup owners."""
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        return UserBusinessProfile.objects.filter(
            user=request.user,
            role=UserBusinessProfile.UserRole.OWNER
        ).exists()

class IsEditor(BasePermission):
    """Allows access only to editors."""
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_editor)

class IsInvestor(BasePermission):
    """Allows access only to investors."""
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_investor)

class CanModifyTransactionAttributes(permissions.BasePermission):
    """
    Custom permission to allow owners, admins, and editors to modify transaction attributes.
    For CREATE operations, checks if user has the right role in their active business profile.
    For UPDATE/DELETE operations, checks if user has the right role for that specific transaction.
    """
    def has_permission(self, request, view):
        # Allow read operations for authenticated users
        if request.method in permissions.SAFE_METHODS:
            return request.user.is_authenticated
        
        # For CREATE operations, check if user has owner/admin/editor role in any business profile
        # (The specific business profile check will happen in the view logic)
        if request.method == 'POST':
            return UserBusinessProfile.objects.filter(
                user=request.user,
                role__in=[
                    UserBusinessProfile.UserRole.OWNER,
                    UserBusinessProfile.UserRole.ADMIN,
                    UserBusinessProfile.UserRole.EDITOR
                ]
            ).exists()
        
        # For other write operations (PUT, PATCH, DELETE), defer to has_object_permission
        return True
    
    def has_object_permission(self, request, view, obj):
        # Check if user can modify transaction attributes for this specific transaction
        return can_modify_transaction_attributes(request.user, obj.startup) 