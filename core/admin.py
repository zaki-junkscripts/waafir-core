from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import Group
from django.urls import reverse
from django.utils.html import format_html
from .models.custom_user import CustomUser
from .models.business_profile import BusinessProfile
from .models.user_business_profile import UserBusinessProfile
from .models.global_settings import GlobalSettings
from .models.ai_prompt_config import AIPromptConfig
from django.apps import apps
from django.contrib.admin.sites import AdminSite
from django.db.models import Sum
from .models.dataroom import Dataroom
from .models.document import Document
from django import forms
from django.urls import path
from .views import dataroom_admin_views as views
from django.core.exceptions import ValidationError
from .admin_filters import (
    IsActiveFilter, 
    OnboardingCompletedFilter, 
    NdaSignedFilter,
    BusinessSegmentFilter,
    UserProfileTypeFilter,
    BusinessProfileUserProfileTypeFilter
)
# Adjust import paths as needed

# Define common admin settings
ITEMS_PER_PAGE = 20

# Unregister the Group model from admin
admin.site.unregister(Group)

# Custom form for BusinessProfile to simplify website field
class BusinessProfileForm(forms.ModelForm):
    # Override the website field to display it like other fields
    website = forms.URLField(widget=forms.TextInput(attrs={'class': 'vTextField'}))
    
    class Meta:
        model = BusinessProfile
        fields = '__all__'

class CustomUserAdmin(UserAdmin):
    list_display = ('email', 'first_name', 'last_name', 'is_onboarding_completed', 'nda_signed', 'created_at')
    list_filter = (IsActiveFilter, OnboardingCompletedFilter, NdaSignedFilter)
    search_fields = ('email', 'first_name', 'last_name')
    ordering = ('email',)
    list_per_page = ITEMS_PER_PAGE
    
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

    def has_delete_permission(self, request, obj=None):
        # If obj is None, we're at the list view, so allow access
        if obj is None:
            return True
        # Prevent users from deleting themselves
        return obj.id != request.user.id
        
    def has_add_permission(self, request):
        """Disable the add functionality for User"""
        return False
        
    def save_model(self, request, obj, form, change):
        """
        Override save_model to set the _admin_save flag
        to prevent the model's save method from overriding is_onboarding_completed
        """
        # Set the flag to indicate this save is from the admin
        obj._admin_save = True
        # Call the parent's save_model
        super().save_model(request, obj, form, change)

# Custom tabular inline for UserBusinessProfile that mimics the user list
class UserBusinessProfileInline(admin.TabularInline):
    model = UserBusinessProfile
    extra = 0
    verbose_name = "Organization User"
    verbose_name_plural = "Organization Users"
    max_num = ITEMS_PER_PAGE  # Limit the number of inline items per page
    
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
    form = BusinessProfileForm
    list_display = ('company_name', 'business_segment', 'user_profile_type', 'team_size', 'created_at', 'upload_files_button')
    search_fields = ('company_name', 'countries_operated')
    list_filter = (BusinessSegmentFilter, UserProfileTypeFilter)
    readonly_fields = ('created_at', 'updated_at', 'lender_api_key_display')
    inlines = [UserBusinessProfileInline]
    list_per_page = ITEMS_PER_PAGE
    
    def lender_api_key_display(self, obj):
        """Display the decrypted lender API key with copy button"""
        if not obj:
            return "-"
        decrypted_key = obj.get_lender_api_key()
        if decrypted_key:
            field_id = f"lender_api_key_{obj.id}"
            return format_html(
                '<div class="lender-api-key-container">'
                '<div class="lender-api-key-input-wrapper">'
                '<input type="text" class="lender-api-key-input" id="{}" value="{}" readonly />'
                '<button type="button" class="copy-lender-api-key-btn" data-field-id="{}" title="Copy to clipboard">'
                '<i class="fas fa-copy"></i> Copy'
                '</button>'
                '</div>'
                '</div>',
                field_id,
                decrypted_key,
                field_id
            )
        return "Not set"
    lender_api_key_display.short_description = "Lender API Key"
    
    def get_fieldsets(self, request, obj=None):
        """
        Dynamically show analytics dashboard field only for startups.
        """
        base_fieldsets = (
            ('Organization Information', {
                'fields': ('company_name', 'business_segment', 'user_profile_type', 'owner', 'lender_api_key_display')
            }),
            ('Business Details', {
                'fields': ('website', 'team_size', 'founded_date')
            }),
            ('Location', {
                'fields': ('address', 'countries_operated')
            }),
            ('Compliance', {
                'fields': ('requires_kyc',),
                'description': 'Configure KYC/AML verification requirements for this Organization.'
            }),
        )
        
        # Only show analytics dashboard field for startups
        if obj and obj.user_profile_type == BusinessProfile.UserProfileType.STARTUP.value:
            analytics_fieldset = ('Analytics Dashboard Access', {
                'fields': ('analytics_dashboard_enabled',),
                'description': 'Override analytics dashboard access for this Startup.'
            })
            base_fieldsets += (analytics_fieldset,)
        
        # Add timestamps fieldset
        timestamps_fieldset = ('Timestamps', {
            'fields': ('created_at', 'updated_at')
        })
        
        return base_fieldsets + (timestamps_fieldset,)
    
    # Enable autocomplete for the owner field
    autocomplete_fields = ['owner']
    
    def upload_files_button(self, obj):
        """Link to manage performance data: upload + view status"""
        if obj.user_profile_type == BusinessProfile.UserProfileType.STARTUP:
            url = reverse('admin_performance_data', args=[obj.id])
            return format_html(
                '''
                <a href="{}" class="p-upload-button" title="Upload files and view status">
                    Upload Files
                </a>
                ''',
                url
            )
        return "-"
    upload_files_button.short_description = format_html('<a>Performance Data</a>')

    def get_deleted_objects(self, objs, request):
        """
        Hook for customizing the delete process for the admin site.
        """
        deletable_objects, model_count, perms_needed, protected = super().get_deleted_objects(objs, request)
        
        # For each organization being deleted
        for obj in objs:
            # Get all users associated with this business profile
            users_to_check = set()
            users_to_check.add(obj.owner)  # Add owner
            for user_profile in obj.user_profiles.all():
                users_to_check.add(user_profile.user)
            
            # Check each user
            for user in users_to_check:
                if not user.user_business_profiles.count() > 1:  # If user has only this organization
                    # Add user to deletable objects
                    deletable_objects.append(user)
                    # Update model count
                    if 'CustomUser' in model_count:
                        model_count['Users'] += 1
                    else:
                        model_count['Users'] = 1

        return deletable_objects, model_count, perms_needed, protected

    def delete_model(self, request, obj):
        # Get all users associated with this business profile
        users_to_check = set()
        # Add the owner to users to check
        users_to_check.add(obj.owner)
        for user_profile in obj.user_profiles.all():
            users_to_check.add(user_profile.user)

        # Delete the business profile first
        super().delete_model(request, obj)

        # Now check each user
        for user in users_to_check:
            # Check if user is linked to any other organizations
            if not user.user_business_profiles.exists():
                # If user is not linked to any other organizations, delete the user
                user.delete()

# Update the CustomUser admin
class CustomUserWithBusinessAdmin(CustomUserAdmin):
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.prefetch_related('user_business_profiles__business_profile')

# Register the models with the admin site
admin.site.register(CustomUser, CustomUserWithBusinessAdmin)

# Update the registration to include verbose names
BusinessProfile._meta.verbose_name = "Organization"
BusinessProfile._meta.verbose_name_plural = "Organizations"
admin.site.register(BusinessProfile, BusinessProfileAdmin)

# Capitalize the field names for filter display
CustomUser._meta.get_field('is_active').verbose_name = "Is Active"
CustomUser._meta.get_field('is_onboarding_completed').verbose_name = "Onboarding Completed"
CustomUser._meta.get_field('nda_signed').verbose_name = "NDA Signed"
BusinessProfile._meta.get_field('business_segment').verbose_name = "Business Segment"
BusinessProfile._meta.get_field('user_profile_type').verbose_name = "Profile Type"
Dataroom._meta.get_field('business_profile').verbose_name = "Organization"
# Create a custom form for Dataroom to handle storage limits with unit selection
class DataroomForm(forms.ModelForm):
    # Simplified storage limit field (always in GB)
    storage_limit_gb = forms.FloatField(
        label="Storage Limit (GB)",
        min_value=0.1,
        initial=1.0,
        help_text="Storage space allocated to this dataroom in gigabytes",
        widget=forms.NumberInput(attrs={'step': '0.1', 'min': '0.1'})
    )
    
    # Simplified max file size field (always in MB)
    max_file_size_mb = forms.FloatField(
        label="Max File Size (MB)",
        min_value=1,
        initial=100,
        help_text="Maximum size for individual files in megabytes",
        widget=forms.NumberInput(attrs={'step': '1', 'min': '1'})
    )
    
    # Add hidden fields for the actual model fields to ensure they're available for validation
    storage_limit = forms.IntegerField(widget=forms.HiddenInput(), required=False)
    max_file_size = forms.IntegerField(widget=forms.HiddenInput(), required=False)
    
    class Meta:
        model = Dataroom
        fields = [
            'name', 'business_profile', 
            'storage_limit_gb', 'max_file_size_mb',
            'storage_limit', 'max_file_size',
            'enable_secure_overlay', 'disable_right_click', 'disable_left_click'
        ]
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        instance = kwargs.get('instance')
        
        if instance and instance.pk:
            # Set the hidden field values
            self.fields['storage_limit'].initial = instance.storage_limit
            self.fields['max_file_size'].initial = instance.max_file_size
            
            # Initialize the storage limit field in GB
            self.initial['storage_limit_gb'] = round(instance.storage_limit / (1024**3), 2)
                
            # Initialize the max file size field in MB
            self.initial['max_file_size_mb'] = round(instance.max_file_size / (1024**2), 2)

    def clean(self):
        cleaned_data = super().clean()
        
        # Process storage limit (always in GB)
        storage_gb = cleaned_data.get('storage_limit_gb')
        if storage_gb:
            # Convert GB to bytes
            storage_bytes = int(storage_gb * (1024**3))
            cleaned_data['storage_limit'] = storage_bytes
            
        # Process max file size (always in MB)
        file_size_mb = cleaned_data.get('max_file_size_mb')
        if file_size_mb:
            # Convert MB to bytes
            file_size_bytes = int(file_size_mb * (1024**2))
            cleaned_data['max_file_size'] = file_size_bytes
        
        # Validate that max_file_size doesn't exceed storage_limit
        if 'max_file_size' in cleaned_data and 'storage_limit' in cleaned_data:
            if cleaned_data['max_file_size'] > cleaned_data['storage_limit']:
                raise forms.ValidationError(
                    "Maximum file size cannot exceed the storage limit. "
                    "Please reduce the file size limit or increase the storage limit."
                )
        
        return cleaned_data
        
    def _post_clean(self):
        """Override _post_clean to handle model validation errors properly"""
        try:
            # Call the parent's _post_clean method
            super()._post_clean()
        except ValidationError as e:
            # If there are validation errors, map them to our form fields
            if hasattr(e, 'error_dict'):
                for field, errors in e.error_dict.items():
                    if field == 'max_file_size':
                        self.add_error('max_file_size_mb', errors)
                    elif field == 'storage_limit':
                        self.add_error('storage_limit_gb', errors)
                    else:
                        self.add_error(field, errors)
            else:
                # If it's a non-field error or just a list of errors
                self.add_error(None, e)
        
    def save(self, commit=True):
        instance = super().save(commit=False)
        
        # Get values from cleaned_data
        if 'storage_limit' in self.cleaned_data:
            instance.storage_limit = self.cleaned_data['storage_limit']
            
        if 'max_file_size' in self.cleaned_data:
            instance.max_file_size = self.cleaned_data['max_file_size']
            
        if commit:
            instance.save()
            
        return instance

# Simplified approach without custom form
class DataroomAdmin(admin.ModelAdmin):
    form = DataroomForm
    list_display = ('name', 'business_profile_name', 'used_storage_display', 'storage_limit_display', 'max_file_size_display', 'storage_usage_percentage')
    search_fields = ('name', 'business_profile__company_name')
    list_filter = (BusinessProfileUserProfileTypeFilter,)
    readonly_fields = ['id', 'created_at', 'updated_at', 'business_profile']
    list_per_page = ITEMS_PER_PAGE
    fieldsets = [
        (None, {
            'fields': ['name', 'business_profile']
        }),
        ('Storage Settings', {
            'fields': ['storage_limit_gb', 'max_file_size_mb'],
            'classes': ['in'],
            'description': 'Configure the storage space and file size limits allocated to this dataroom'
        }),
        ('Security Settings', {
            'fields': ('enable_secure_overlay', 'disable_right_click', 'disable_left_click')
        }),
        ('Hidden Fields', {
            'fields': ['storage_limit', 'max_file_size'],
            'classes': ['hidden'],
        }),
    ]
    
    def has_add_permission(self, request):
        """Disable the add functionality for Dataroom"""
        return False
    
    def get_urls(self):
        urls = super().get_urls()
        
        custom_urls = [
            path(
                '<path:object_id>/file-size-limit/',
                self.admin_site.admin_view(views.dataroom_file_size_limit_view),
                name='core_dataroom_file-size-limit',
            ),
        ]
        return custom_urls + urls
    
    def save_model(self, request, obj, form, change):
        """The form's save method already handles conversion to bytes"""
        super().save_model(request, obj, form, change)
    
    def business_profile_name(self, obj):
        return obj.business_profile.company_name
    business_profile_name.short_description = "Organization"
    
    def used_storage_display(self, obj):
        return obj.used_storage_gb
    used_storage_display.short_description = "Used Storage"
    
    def storage_limit_display(self, obj):
        """Display storage limit in the most appropriate unit"""
        bytes_value = obj.storage_limit
        
        if bytes_value >= 1024**3:
            # Display in GB if >= 1GB
            value = round(bytes_value / (1024**3), 2)
            return f"{value} GB"
        else:
            # Display in MB
            value = round(bytes_value / (1024**2), 2)
            return f"{value} MB"
    storage_limit_display.short_description = "Storage Limit"
    
    def max_file_size_display(self, obj):
        """Display max file size in the most appropriate unit"""
        bytes_value = obj.max_file_size
        
        if bytes_value >= 1024**2:
            # Display in MB if >= 1MB
            value = round(bytes_value / (1024**2), 2)
            return f"{value} MB"
        else:
            # Display in KB
            value = round(bytes_value / 1024, 2)
            return f"{value} KB"
    max_file_size_display.short_description = "Max File Size"
    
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
            
            # Add file size limit percentage compared to storage limit
            if dataroom.storage_limit > 0:
                file_size_percentage = (dataroom.max_file_size / dataroom.storage_limit) * 100
                extra_context['file_size_percentage'] = file_size_percentage
                
                # Add warning if file size is too large compared to storage limit
                if file_size_percentage > 80:
                    extra_context['file_size_warning'] = True
                    extra_context['file_size_warning_message'] = (
                        f"The maximum file size ({dataroom.max_file_size_formatted}) is "
                        f"{file_size_percentage:.1f}% of the total storage limit "
                        f"({dataroom.storage_limit_formatted}). Consider setting a lower value "
                        f"to allow for multiple file uploads."
                    )
            
            # Add a URL for the file size limit page
            extra_context['file_size_limit_url'] = reverse(
                'admin:core_dataroom_file-size-limit', 
                args=[dataroom.pk]
            )
        
        return super().change_view(request, object_id, form_url, extra_context=extra_context)
    
    class Media:
        js = ('js/admin/dataroom_admin.js',)
        css = {
            'all': ('css/admin/dataroom_admin.css',)
        }

# Register Dataroom with the admin site
admin.site.register(Dataroom, DataroomAdmin)

# Global Settings Admin
class GlobalSettingsAdmin(admin.ModelAdmin):
    """
    Admin interface for Global Settings.
    This is a singleton model, so we customize the admin to reflect that.
    """
    
    fieldsets = (
        ('Compliance Settings', {
            'fields': ('kyc_required_for_new_users',),
            'description': 'Configure compliance and regulatory requirements for new users.'
        }),
        ('Analytics Dashboard Settings', {
            'fields': ('analytics_dashboard_enabled',),
            'description': 'Configure analytics dashboard access for new users.'
        }),
        ('System Information', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',),
        }),
    )
    
    readonly_fields = ('created_at', 'updated_at')
    
    def has_add_permission(self, request):
        """
        Disable the 'Add' button since only one instance should exist.
        """
        # If settings already exist, don't allow adding more
        return not GlobalSettings.objects.exists()
    
    def has_delete_permission(self, request, obj=None):
        """
        Prevent deletion of the settings instance.
        """
        return False
    
    def changelist_view(self, request, extra_context=None):
        """
        Redirect to the change view if settings exist, otherwise show the add form.
        """
        if GlobalSettings.objects.exists():
            obj = GlobalSettings.objects.first()
            return self.change_view(request, str(obj.pk), '', extra_context)
        return super().changelist_view(request, extra_context)
    
    def save_model(self, request, obj, form, change):
        """
        Override save to ensure singleton pattern and clear cache.
        """
        super().save_model(request, obj, form, change)
        # Cache is automatically cleared in the model's save method
    
    class Media:
        css = {
            'all': ('css/admin/global_settings.css',)
        }

# Register Global Settings
admin.site.register(GlobalSettings, GlobalSettingsAdmin)


# AI Prompt Configuration Admin
class AIPromptConfigAdmin(admin.ModelAdmin):
    """
    Admin interface for AI Prompt Configurations.
    For full sandbox functionality, use the AI Sandbox (/admin/ai-sandbox/).
    """
    
    list_display = ('name', 'feature', 'status', 'version', 'max_tokens', 'temperature', 'updated_at')
    list_filter = ('feature', 'status')
    search_fields = ('name', 'description')
    readonly_fields = ('version', 'committed_at', 'committed_by', 'last_test_at', 'last_test_success', 'created_at', 'updated_at')
    list_per_page = ITEMS_PER_PAGE
    ordering = ('feature', '-status', '-updated_at')
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('feature', 'name', 'description', 'status')
        }),
        ('Prompts', {
            'fields': ('system_prompt', 'user_prompt_template'),
            'classes': ('wide',),
        }),
        ('Template Structure', {
            'fields': ('template_structure',),
            'classes': ('wide',),
            'description': 'JSON structure defining the folder hierarchy (only for AI Organize). Each leaf node should contain an empty array. Example: {"Corporate Documents": {"Certificate": []}}'
        }),
        ('Configuration', {
            'fields': ('max_tokens', 'temperature')
        }),
        ('Tracking', {
            'fields': ('version', 'committed_at', 'committed_by', 'last_test_at', 'last_test_success'),
            'classes': ('collapse',),
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',),
        }),
    )
    
    def get_fieldsets(self, request, obj=None):
        """Show template_structure only for AI Organize feature."""
        # Get base fieldsets
        fieldsets = list(self.fieldsets)
        
        # Remove template_structure fieldset if not AI Organize
        if obj and obj.feature != AIPromptConfig.FeatureType.AI_ORGANIZE:
            fieldsets = [fs for fs in fieldsets if fs[0] != 'Template Structure']
        elif obj is None:
            # For new objects, show all fieldsets (user will select feature)
            pass
        
        return fieldsets
    
    def get_readonly_fields(self, request, obj=None):
        """Make status readonly for committed prompts."""
        readonly = list(self.readonly_fields)
        if obj and obj.status == AIPromptConfig.Status.COMMITTED:
            readonly.append('status')
        return readonly
    
    def change_view(self, request, object_id, form_url='', extra_context=None):
        """Add link to AI Sandbox in the change view."""
        extra_context = extra_context or {}
        extra_context['ai_sandbox_url'] = '/admin/ai-sandbox/'
        return super().change_view(request, object_id, form_url, extra_context=extra_context)
    
    class Media:
        css = {
            'all': ('css/admin/ai_prompt_config.css',)
        }
        js = ('js/admin/ai_prompt_config_format_requirements.js',)

# Register AI Prompt Configuration
admin.site.register(AIPromptConfig, AIPromptConfigAdmin)




# Also update the app label
core_app = apps.get_app_config('core')
core_app.verbose_name = "Organization Management"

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
