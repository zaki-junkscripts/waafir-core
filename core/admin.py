from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import Group
from django.urls import reverse
from django.utils.html import format_html
from .models.custom_user import CustomUser
from .models.business_profile import BusinessProfile
from .models.user_business_profile import UserBusinessProfile
from django.apps import apps
from django.contrib.admin.sites import AdminSite
from django.db.models import Sum
from .models.dataroom import Dataroom
from .models.document import Document
# Adjust import paths as needed

# Unregister the Group model from admin
admin.site.unregister(Group)

class CustomUserAdmin(UserAdmin):
    list_display = ('email', 'first_name', 'last_name', 'is_onboarding_completed', 'nda_signed', 'created_at')
    list_filter = ('is_active', 'is_onboarding_completed', 'nda_signed')
    search_fields = ('email', 'first_name', 'last_name')
    ordering = ('email',)
    
    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        ('Personal info', {'fields': ('first_name', 'last_name')}),
        ('Onboarding', {'fields': ('is_onboarding_completed', 'nda_signed', 'two_factor_enabled')}),
        ('Permissions', {'fields': ('is_active', 'is_superuser')}),
        ('Important dates', {'fields': ('last_login', 'date_joined', 'created_at', 'updated_at')}),
    )
    
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('email', 'password1', 'password2', 'first_name', 'last_name'),
        }),
    )
    
    readonly_fields = ('email', 'created_at', 'updated_at', 'last_login', 'date_joined')

# Custom tabular inline for UserBusinessProfile that mimics the user list
class UserBusinessProfileInline(admin.TabularInline):
    model = UserBusinessProfile
    extra = 0
    verbose_name = "Account User"
    verbose_name_plural = "Account Users"
    
    # Define the fields to display
    fields = ('user', 'role', 'email_display')
    readonly_fields = ('email_display',)
    
    # Enable autocomplete for user selection
    autocomplete_fields = ['user']
    
    # Custom methods to display user information
    def email_display(self, obj):
        if obj.user:
            return obj.user.email
        return "-"
    email_display.short_description = "Email"
    
    # Override formfield_for_foreignkey to customize the user dropdown
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "user":
            kwargs["queryset"] = CustomUser.objects.order_by('email')
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

class BusinessProfileAdmin(admin.ModelAdmin):
    list_display = ('company_name', 'business_segment', 'user_profile_type', 'team_size', 'created_at')
    search_fields = ('company_name', 'countries_operated')
    list_filter = ('business_segment', 'user_profile_type')
    readonly_fields = ('created_at', 'updated_at')
    inlines = [UserBusinessProfileInline]
    
    fieldsets = (
        ('Account Information', {
            'fields': ('company_name', 'business_segment', 'user_profile_type', 'owner')
        }),
        ('Business Details', {
            'fields': ('website', 'team_size', 'founded_date')
        }),
        ('Location', {
            'fields': ('address', 'countries_operated')
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at')
        }),
    )
    
    # Enable autocomplete for the owner field
    autocomplete_fields = ['owner']

# Update the CustomUser admin
class CustomUserWithBusinessAdmin(CustomUserAdmin):
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.prefetch_related('user_business_profiles__business_profile')

# Register the models with the admin site
admin.site.register(CustomUser, CustomUserWithBusinessAdmin)

# Update the registration to include verbose names
BusinessProfile._meta.verbose_name = "Account"
BusinessProfile._meta.verbose_name_plural = "Accounts"
admin.site.register(BusinessProfile, BusinessProfileAdmin)

# Also update the app label
core_app = apps.get_app_config('core')
core_app.verbose_name = "Account Management"

# Add this to the bottom of the file
# Monkey patch the AdminSite.index method to include our custom context
original_index = AdminSite.index

def custom_index(self, request, extra_context=None):
    """Add dataroom storage statistics to the admin index page"""
    # Calculate storage usage for each dataroom
    dataroom_storage = []
    
    for dataroom in Dataroom.objects.all():
        # Sum the size of all documents in the dataroom
        total_size = dataroom.documents.filter(archived=False).aggregate(
            total=Sum('size')
        )['total'] or 0
        
        dataroom_storage.append({
            'name': dataroom.name,
            'storage_used': total_size
        })
    
    # Create or update the extra_context
    if extra_context is None:
        extra_context = {}
    extra_context['dataroom_storage'] = dataroom_storage
    
    # Call the original index method with our updated context
    return original_index(self, request, extra_context)

# Add this method right after the custom_index function
def has_permission(self, request):
    """
    Return True if the given HttpRequest has permission to view
    the admin site. Override to allow superusers without staff status.
    """
    return bool(request.user and request.user.is_superuser)

# Replace the original index method with our custom one
AdminSite.index = custom_index
# Add the has_permission override
AdminSite.has_permission = has_permission
