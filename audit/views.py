from django.shortcuts import render
from rest_framework import viewsets, permissions, views
from rest_framework.response import Response
from auditlog.models import LogEntry
from audit.models import LogEntryMaskedEmail
from django.contrib.contenttypes.models import ContentType
from rest_framework.pagination import PageNumberPagination
from django.views.generic import TemplateView
from django.contrib.auth.mixins import LoginRequiredMixin
from datetime import datetime
import json
from core.models import BusinessProfile, UserBusinessProfile
from django.db.models import Q
from core.permissions import is_business_owner
from django.shortcuts import get_object_or_404
from django.contrib.auth.mixins import AccessMixin
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.contrib import messages
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect

# Create your views here.

# Action mapping
ACTION_MAPPING = {
    'create': 0,
    'update': 1,
    'delete': 2
}

class StartupOwnerRequiredMixin(AccessMixin):
    """
    CBV mixin that verifies the current user is a startup owner.
    """
    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        
        # Check if user is a startup owner
        is_owner = UserBusinessProfile.objects.filter(
            user=request.user,
            role=UserBusinessProfile.UserRole.OWNER
        ).exists()
        
        if not is_owner:
            messages.error(request, "You must be a startup owner to access audit logs.")
            return HttpResponseRedirect(reverse('dashboard'))
        
        return super().dispatch(request, *args, **kwargs)

class AuditLogPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100

class IsStartupOwnerOrViewingOwnLogs(permissions.BasePermission):
    """
    Custom permission to allow:
    1. Startup owners to view logs of all users in their startup
    2. Regular users to view only their own logs
    """
    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        
        # Check if filtering by business profile
        business_profile_id = request.query_params.get('business_profile', None)
        if business_profile_id:
            try:
                business_profile = BusinessProfile.objects.get(id=business_profile_id)
                # Only allow if user is owner of this business profile
                return is_business_owner(request.user, business_profile)
            except BusinessProfile.DoesNotExist:
                return False
        
        # Check if filtering by user_id
        user_id = request.query_params.get('user_id', None)
        if user_id and user_id != str(request.user.id):
            # Only startup owners can filter by other users
            owned_business_profiles = BusinessProfile.objects.filter(
                user_profiles__user=request.user,
                user_profiles__role=UserBusinessProfile.UserRole.OWNER
            )
            return owned_business_profiles.exists()
            
        # Regular authenticated users can view their own logs
        return True

class BusinessUsersView(views.APIView):
    """API endpoint to get users in a specific business profile"""
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request, business_id):
        # Get the business profile
        business_profile = get_object_or_404(BusinessProfile, id=business_id)
        
        # Check if user is owner of this business
        if not is_business_owner(request.user, business_profile):
            return Response({"detail": "You do not have permission to view users for this business."}, status=403)
        
        # Get all users with their roles
        user_profiles = UserBusinessProfile.objects.filter(
            business_profile=business_profile
        ).select_related('user')
        
        users_data = []
        for profile in user_profiles:
            users_data.append({
                'id': str(profile.user.id),
                'name': f"{profile.user.first_name} {profile.user.last_name}",
                'email': profile.user.email,
                'role': profile.get_role_display()
            })
        
        return Response(users_data)

class TeamMembersView(views.APIView):
    """API endpoint to get all team members across all businesses owned by the user"""
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        # Get businesses where the user is an owner
        owned_business_profiles = BusinessProfile.objects.filter(
            user_profiles__user=request.user,
            user_profiles__role=UserBusinessProfile.UserRole.OWNER
        )
        
        if not owned_business_profiles.exists():
            return Response([])
        
        # Get all team members from all owned businesses
        user_profiles = UserBusinessProfile.objects.filter(
            business_profile__in=owned_business_profiles
        ).select_related('user', 'business_profile')
        
        users_data = []
        seen_user_ids = set()  # To avoid duplicate users
        
        for profile in user_profiles:
            user_id = str(profile.user.id)
            
            # Skip if we've already added this user
            if user_id in seen_user_ids:
                continue
                
            users_data.append({
                'id': user_id,
                'name': f"{profile.user.first_name} {profile.user.last_name}",
                'email': profile.user.email,
                'role': profile.get_role_display(),
                'business': profile.business_profile.company_name
            })
            
            seen_user_ids.add(user_id)
        
        return Response(users_data)

class ContentTypeListView(views.APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        # Get all content types that have audit logs
        content_types = ContentType.objects.filter(
            id__in=LogEntry.objects.values_list('content_type', flat=True).distinct()
        ).values_list('model', flat=True)
        return Response(list(content_types))

class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [permissions.IsAuthenticated, IsStartupOwnerOrViewingOwnLogs]
    pagination_class = AuditLogPagination

    def get_queryset(self):
        user = self.request.user
        
        # Get all organization IDs where the user has a role (any role)
        user_organization_ids = UserBusinessProfile.objects.filter(
            user=user
        ).values_list('business_profile_id', flat=True).distinct()
        
        # Get business profiles where the user is an owner (for special permissions)
        owned_business_profiles = BusinessProfile.objects.filter(
            user_profiles__user=user,
            user_profiles__role=UserBusinessProfile.UserRole.OWNER
        )
        owned_organization_ids = list(owned_business_profiles.values_list('id', flat=True))
        
        # Get the active business profile from session (for filtering if needed)
        active_profile_id = self.request.session.get('active_business_profile_id')
        active_organization_id = None
        
        if active_profile_id:
            try:
                active_business_profile = UserBusinessProfile.objects.get(
                    id=active_profile_id,
                    user=user
                )
                if active_business_profile.business_profile:
                    active_organization_id = active_business_profile.business_profile.id
            except UserBusinessProfile.DoesNotExist:
                pass

        # Filter log entries by organization_id where user has a role
        # This ensures users only see logs from organizations they belong to
        log_ids = LogEntryMaskedEmail.objects.filter(
            organization_id__in=user_organization_ids
        )
        
        # If user has selected a specific organization, filter by it
        if active_organization_id and active_organization_id in user_organization_ids:
            log_ids = log_ids.filter(organization_id=active_organization_id)
        
        log_ids = log_ids.values_list('log_entry_id', flat=True)
        
        # Filter LogEntry by the found log IDs
        queryset = LogEntry.objects.filter(
            Q(id__in=log_ids)
        ).select_related('content_type', 'masked_email_info').distinct()
        
        # Filter by content type if specified
        content_type = self.request.query_params.get('content_type', None)
        if content_type:
            try:
                content_type_obj = ContentType.objects.get(model=content_type.lower())
                queryset = queryset.filter(content_type=content_type_obj)
            except ContentType.DoesNotExist:
                pass

        # Filter by action if specified
        action = self.request.query_params.get('action', None)
        if action and action.lower() in ACTION_MAPPING:
            queryset = queryset.filter(action=ACTION_MAPPING[action.lower()])

        # Filter by date range if specified
        date_range = self.request.query_params.get('date_range', None)
        if date_range:
            try:
                start_date_str, end_date_str = date_range.split(' - ')
                start_date = datetime.strptime(start_date_str.strip(), '%m/%d/%Y %H:%M:%S')
                end_date = datetime.strptime(end_date_str.strip(), '%m/%d/%Y %H:%M:%S')
                queryset = queryset.filter(
                    timestamp__gte=start_date,
                    timestamp__lte=end_date
                )
            except (ValueError, AttributeError) as e:
                print(f"Date parsing error: {e}")
                pass

        # Filter by user IDs if requested (only available to business owners)
        user_ids = self.request.query_params.getlist('user_id', [])
        if user_ids and owned_business_profiles.exists():
            user_ids = [str(user_id) for user_id in user_ids]
            # Filter by actor_id while maintaining organization context
            queryset = queryset.filter(actor_id__in=user_ids)

        # Filter by description text if provided
        description_search = self.request.query_params.get('description_search', None)
        if description_search:
            queryset = queryset.filter(
                Q(changes__icontains=description_search) | 
                Q(object_repr__icontains=description_search)
            )

        return queryset.order_by('-timestamp')

    def get_change_description(self, log_entry):
        """Generate a human-readable description of what changed."""
        try:
            changes = log_entry.changes
            if isinstance(changes, str):
                changes = json.loads(changes)

            # Get a readable name for the object
            object_name = log_entry.object_repr or f"{log_entry.content_type.model} #{log_entry.object_id}"
            
            # Handle different action types
            if log_entry.action == 0:  # Create
                return f"Created {log_entry.content_type.model}: {object_name}"
                
            elif log_entry.action == 2:  # Delete
                return f"Deleted {log_entry.content_type.model}: {object_name}"
                
            elif log_entry.action == 1:  # Update
                if not changes:
                    return f"Updated {log_entry.content_type.model}: {object_name}"
                
                # Format each change in a readable way
                change_descriptions = []
                for field, value in changes.items():
                    field_name = field.replace('_', ' ').title()
                    
                    if isinstance(value, list) and len(value) == 2:
                        old_val, new_val = value
                        # Handle empty or null values
                        if old_val in [None, "", "null", "None"]:
                            change_descriptions.append(f"Set {field_name} to '{new_val}'")
                        elif new_val in [None, "", "null", "None"]:
                            change_descriptions.append(f"Cleared {field_name}")
                        else:
                            change_descriptions.append(f"Changed {field_name} from '{old_val}' to '{new_val}'")
                    elif isinstance(value, dict) and 'old' in value and 'new' in value:
                        old_val, new_val = value['old'], value['new']
                        if old_val in [None, "", "null", "None"]:
                            change_descriptions.append(f"Set {field_name} to '{new_val}'")
                        elif new_val in [None, "", "null", "None"]:
                            change_descriptions.append(f"Cleared {field_name}")
                        else:
                            change_descriptions.append(f"Changed {field_name} from '{old_val}' to '{new_val}'")
                
                if change_descriptions:
                    changes_text = "; ".join(change_descriptions)
                    return f"{object_name}: {changes_text}"
                
            return f"Modified {log_entry.content_type.model}: {object_name}"
            
        except (json.JSONDecodeError, AttributeError) as e:
            return f"Changes not available for {log_entry.content_type.model} #{log_entry.object_id}"

    @method_decorator(csrf_protect)
    def list(self, request):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        
        if page is not None:
            data = self.format_logs(page)
            return self.get_paginated_response(data)
        
        data = self.format_logs(queryset)
        return Response(data)
    
    def format_logs(self, queryset):
        return [{
            'id': str(log.id),
            'timestamp': log.timestamp,
            'action': log.get_action_display(),
            'content_type': log.content_type.model.capitalize() if log.content_type else 'Unknown',
            'object_id': str(log.object_id) if log.object_id else None,
            'object_repr': log.object_repr or 'Deleted Object',
            'actor': {
                'id': str(log.actor_id) if log.actor_id else None,
                'name': self._get_actor_name(log),
                'email': None,  # Don't send the actual email
                'masked_email': (
                    log.masked_email_info.masked_email if hasattr(log, 'masked_email_info') and log.masked_email_info 
                    else None
                ),
                'business': self.get_business_from_log_entry(log),
                'is_deleted': not bool(log.actor_id)  # Changed to check actor_id instead of actor
            },
            'changes': log.changes,
            'remote_addr': log.remote_addr,
            'additional_data': log.additional_data
        } for log in queryset]
        
    def _get_actor_name(self, log):
        """Helper method to get actor name with proper fallbacks"""
        if log.actor:
            return f"{log.actor.first_name} {log.actor.last_name}"
        elif hasattr(log, 'masked_email_info') and log.masked_email_info:
            return log.masked_email_info.user_name or "Deleted User"
        elif log.object_repr and 'email' in log.object_repr.lower():
            # Try to extract information from object_repr if it contains email
            return log.object_repr
        else:
            return "Deleted User"

    def get_business_from_log_entry(self, log_entry):
        """
        Get the business profile based on the organization_id saved with the log entry.
        This ensures we show the correct organization where the action occurred,
        even if the user has been removed from that organization.
        """
        try:
            # Get organization_id from the LogEntryMaskedEmail (saved when log was created)
            if hasattr(log_entry, 'masked_email_info') and log_entry.masked_email_info:
                organization_id = log_entry.masked_email_info.organization_id
                if organization_id:
                    # Get the business profile for this organization_id
                    try:
                        business_profile = BusinessProfile.objects.get(id=organization_id)
                        
                        # Try to get the user's role in this specific organization
                        # If user has been removed, this will be None, which is fine
                        role_display = None
                        if log_entry.actor:
                            try:
                                user_profile = UserBusinessProfile.objects.get(
                                    user=log_entry.actor,
                                    business_profile_id=organization_id
                                )
                                role_display = user_profile.get_role_display()
                            except UserBusinessProfile.DoesNotExist:
                                # User no longer has a role in this organization
                                # This is fine - we'll just show the organization name without role
                                pass
                        
                        return {
                            'id': str(business_profile.id),
                            'name': business_profile.company_name,
                            'role': role_display or 'Access Revoked'  # Will be None if user removed from org
                        }
                    except BusinessProfile.DoesNotExist:
                        # Organization was deleted - this shouldn't happen often
                        return None
            
            # Fallback: if no organization_id saved (legacy data), try to get from user
            if log_entry.actor:
                user_profile = UserBusinessProfile.objects.filter(
                    user=log_entry.actor
                ).select_related('business_profile').first()
                if user_profile:
                    return {
                        'id': str(user_profile.business_profile.id),
                        'name': user_profile.business_profile.company_name,
                        'role': user_profile.get_role_display()
                    }
            return None
        except Exception:
            return None

class AuditLogView(LoginRequiredMixin, TemplateView):
    template_name = 'audit/audit_logs.html'
    login_url = 'login'
    
    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        
        # Get active business profile from session
        active_profile_id = request.session.get('active_business_profile_id')
        if active_profile_id:
            try:
                # Get the active business profile
                active_business_profile = UserBusinessProfile.objects.get(
                    id=active_profile_id,
                    user=request.user
                )
                # Check if user is owner of the active business profile
                if active_business_profile.role != UserBusinessProfile.UserRole.OWNER:
                    messages.error(request, "You must be a startup owner to access audit logs for this organization.")
                    return HttpResponseRedirect(reverse('dashboard'))
            except UserBusinessProfile.DoesNotExist:
                messages.error(request, "Active business profile not found.")
                return HttpResponseRedirect(reverse('dashboard'))
        else:
            # Check if user is a startup owner of any business
            is_owner = UserBusinessProfile.objects.filter(
                user=request.user,
                role=UserBusinessProfile.UserRole.OWNER
            ).exists()
            
            if not is_owner:
                messages.error(request, "You must be a startup owner to access audit logs.")
                return HttpResponseRedirect(reverse('dashboard'))
        
        return super().dispatch(request, *args, **kwargs)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        
        # Check if user is a startup owner
        context['is_startup_owner'] = UserBusinessProfile.objects.filter(
            user=user,
            role=UserBusinessProfile.UserRole.OWNER
        ).exists()
        
        # Add owned business profiles to context
        if context['is_startup_owner']:
            context['owned_business_profiles'] = BusinessProfile.objects.filter(
                user_profiles__user=user,
                user_profiles__role=UserBusinessProfile.UserRole.OWNER
            )
            
        return context
