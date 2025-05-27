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
from django.urls import path
from .views import dataroom_admin_views as views
from django.core.exceptions import ValidationError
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

    def has_delete_permission(self, request, obj=None):
        # If obj is None, we're at the list view, so allow access
        if obj is None:
            return True
        # Prevent users from deleting themselves
        return obj.id != request.user.id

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

# Create a custom form for Dataroom to handle storage limits with unit selection
class DataroomForm(forms.ModelForm):
    # Add fields for storage limit value and unit
    storage_limit_value = forms.FloatField(
        label="Storage Limit Value",
        min_value=0.1,
        help_text="Enter the storage limit value",
        widget=forms.NumberInput(attrs={'step': '0.1', 'min': '0.1'})
    )
    
    storage_limit_unit = forms.ChoiceField(
        label="Unit",
        choices=[('MB', 'MB'), ('GB', 'GB')],
        initial='GB',
        help_text="Select the unit for storage limit"
    )
    
    # Add fields for max file size value and unit
    max_file_size_value = forms.FloatField(
        label="Max File Size Value",
        min_value=0.1,
        help_text="Enter the maximum file size value",
        widget=forms.NumberInput(attrs={'step': '0.1', 'min': '0.1'})
    )
    
    max_file_size_unit = forms.ChoiceField(
        label="Unit",
        choices=[('KB', 'KB'), ('MB', 'MB')],
        initial='MB',
        help_text="Select the unit for max file size"
    )
    
    # Add hidden fields for the actual model fields to ensure they're available for validation
    storage_limit = forms.IntegerField(widget=forms.HiddenInput(), required=False)
    max_file_size = forms.IntegerField(widget=forms.HiddenInput(), required=False)
    
    class Meta:
        model = Dataroom
        fields = [
            'name', 'business_profile', 
            'storage_limit_value', 'storage_limit_unit',
            'max_file_size_value', 'max_file_size_unit',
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
            
            # Initialize the storage limit fields based on the stored bytes value
            bytes_value = instance.storage_limit
            
            # Default to GB for larger values, MB for smaller values
            if bytes_value >= 1024**3:
                # Convert to GB
                self.initial['storage_limit_value'] = round(bytes_value / (1024**3), 2)
                self.initial['storage_limit_unit'] = 'GB'
            else:
                # Convert to MB
                self.initial['storage_limit_value'] = round(bytes_value / (1024**2), 2)
                self.initial['storage_limit_unit'] = 'MB'
                
            # Initialize the max file size fields
            file_size_bytes = instance.max_file_size
            
            # Default to MB for larger values, KB for smaller values
            if file_size_bytes >= 1024**2:
                # Convert to MB
                self.initial['max_file_size_value'] = round(file_size_bytes / (1024**2), 2)
                self.initial['max_file_size_unit'] = 'MB'
            else:
                # Convert to KB
                self.initial['max_file_size_value'] = round(file_size_bytes / 1024, 2)
                self.initial['max_file_size_unit'] = 'KB'

    def clean(self):
        cleaned_data = super().clean()
        
        # Process storage limit
        storage_value = cleaned_data.get('storage_limit_value')
        storage_unit = cleaned_data.get('storage_limit_unit')
        
        if storage_value and storage_unit:
            # Convert to bytes based on the selected unit
            if storage_unit == 'GB':
                storage_bytes = int(storage_value * (1024**3))
            else:  # MB
                storage_bytes = int(storage_value * (1024**2))
            
            # Add to cleaned_data for model validation
            cleaned_data['storage_limit'] = storage_bytes
            
        # Process max file size
        file_size_value = cleaned_data.get('max_file_size_value')
        file_size_unit = cleaned_data.get('max_file_size_unit')
        
        if file_size_value and file_size_unit:
            # Convert to bytes based on the selected unit
            if file_size_unit == 'MB':
                file_size_bytes = int(file_size_value * (1024**2))
            else:  # KB
                file_size_bytes = int(file_size_value * 1024)
            
            # Add to cleaned_data for model validation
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
                        self.add_error('max_file_size_value', errors)
                    elif field == 'storage_limit':
                        self.add_error('storage_limit_value', errors)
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
    list_filter = ('business_profile__user_profile_type',)
    readonly_fields = ['id', 'created_at', 'updated_at']
    fieldsets = [
        (None, {
            'fields': ['name', 'business_profile']
        }),
        ('Storage Settings', {
            'fields': ['storage_limit_value', 'storage_limit_unit', 'max_file_size_value', 'max_file_size_unit'],
            'classes': ['collapse', 'in'],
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
    business_profile_name.short_description = "Business Profile"
    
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
