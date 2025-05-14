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
from django import forms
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

# Simplified approach without custom form
class DataroomAdmin(admin.ModelAdmin):
    list_display = ('name', 'business_profile_name', 'used_storage_display', 'storage_limit_display', 'storage_usage_percentage')
    search_fields = ('name', 'business_profile__company_name')
    list_filter = ('business_profile__user_profile_type',)
    
    # Define fieldsets with storage_limit (not storage_limit_gb yet)
    fieldsets = (
        ('Dataroom Information', {
            'fields': ('name', 'business_profile')
        }),
        ('Storage Settings', {
            'fields': ('storage_limit',),
            'description': 'Configure the storage space allocated to this dataroom (in GB)'
        }),
        ('Security Settings', {
            'fields': ('enable_secure_overlay', 'disable_right_click', 'disable_left_click')
        }),
    )
    
    readonly_fields = ('name', 'business_profile')
    
    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        
        # Only modify the form fields if storage_limit exists
        if 'storage_limit' in form.base_fields:
            # Directly modify the storage_limit field to display in GB
            field = form.base_fields['storage_limit']
            field.help_text = "Storage limit in GB (1 GB = 1,073,741,824 bytes)"
            field.label = "Storage Limit (GB)"
            
            # Change the widget to a NumberInput with appropriate settings
            from django import forms
            field.widget = forms.NumberInput(attrs={
                'step': '0.1',
                'min': '0.1',
                'placeholder': 'Enter GB value'
            })
            
            # If we have an object, update the initial value to show GB instead of bytes
            if obj:
                # Convert from bytes to GB for display
                field.initial = round(obj.storage_limit / (1024**3), 2)
                
                # Add context data for the template
                form.current_usage = obj.used_storage_gb
                form.usage_percentage = obj.storage_percentage
        
        return form
    
    def save_model(self, request, obj, form, change):
        """Convert the GB value from the form to bytes before saving"""
        if 'storage_limit' in form.cleaned_data and form.cleaned_data['storage_limit']:
            # The form field now contains GB value, convert to bytes
            gb_value = float(form.cleaned_data['storage_limit'])
            # Convert GB to bytes for storage
            obj.storage_limit = int(gb_value * (1024**3))
            print(f"Saving storage limit: {gb_value} GB = {obj.storage_limit} bytes")
        
        super().save_model(request, obj, form, change)
    
    def business_profile_name(self, obj):
        return obj.business_profile.company_name
    business_profile_name.short_description = "Business Profile"
    
    def used_storage_display(self, obj):
        return f"{obj.used_storage_gb} GB"
    used_storage_display.short_description = "Used Storage"
    
    def storage_limit_display(self, obj):
        return f"{obj.storage_limit_gb} GB"
    storage_limit_display.short_description = "Storage Limit"
    
    def storage_usage_percentage(self, obj):
        percentage = obj.storage_percentage
        color_class = ""
        if percentage >= 90:
            color_class = "style='color:red; font-weight:bold;'"
        elif percentage >= 70:
            color_class = "style='color:orange; font-weight:bold;'"
        elif percentage >= 50:
            color_class = "style='color:blue;'"
        
        # Format the percentage value as a string before passing to format_html
        formatted_percentage = f"{percentage:.2f}%"
        return format_html("<span {0}>{1}</span>", color_class, formatted_percentage)
    storage_usage_percentage.short_description = "Usage"
    
    def change_view(self, request, object_id, form_url='', extra_context=None):
        """Add current storage usage to the context"""
        extra_context = extra_context or {}
        
        # Get the dataroom object
        dataroom = self.get_object(request, object_id)
        if dataroom:
            # Add usage data to the context
            extra_context['current_usage'] = dataroom.used_storage_gb
            extra_context['usage_percentage'] = dataroom.storage_percentage
        
        return super().change_view(request, object_id, form_url, extra_context=extra_context)
    
    class Media:
        js = ('js/admin/dataroom_admin.js',)

# Register Dataroom with the admin site
admin.site.register(Dataroom, DataroomAdmin)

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
