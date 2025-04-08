from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import Group
from .models.custom_user import CustomUser
from .models.business_profile import BusinessProfile
from .models.user_business_profile import UserBusinessProfile
from django.apps import apps
# Adjust import paths as needed

# Unregister the Group model from admin
admin.site.unregister(Group)

class CustomUserAdmin(UserAdmin):
    list_display = ('email', 'first_name', 'last_name', 'is_staff', 'is_onboarding_completed', 'nda_signed')
    list_filter = ('is_staff', 'is_superuser', 'is_active', 'is_onboarding_completed', 'nda_signed')
    search_fields = ('email', 'first_name', 'last_name')
    ordering = ('email',)
    
    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        ('Personal info', {'fields': ('first_name', 'last_name')}),
        ('Onboarding', {'fields': ('is_onboarding_completed', 'nda_signed', 'two_factor_enabled')}),
        ('Permissions', {'fields': ('is_active', 'is_staff', 'is_superuser')}),
        ('Important dates', {'fields': ('last_login', 'date_joined', 'created_at', 'updated_at')}),
    )
    
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('email', 'password1', 'password2', 'first_name', 'last_name'),
        }),
    )
    
    readonly_fields = ('created_at', 'updated_at')

class UserBusinessProfileInline(admin.TabularInline):
    model = UserBusinessProfile
    extra = 0
    readonly_fields = ('created_at', 'updated_at')
    verbose_name = "Account User"
    verbose_name_plural = "Account Users"
    
    # Add fields to display in the inline
    fields = ('user', 'role', 'created_at', 'updated_at')
    autocomplete_fields = ['user']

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
            'fields': ('website', 'team_size', 'founded_date', 'current_stage')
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

# Update the CustomUser admin to include the UserBusinessProfile inline
# But don't show it as a separate tab
class CustomUserWithBusinessAdmin(CustomUserAdmin):
    # Remove the inline to prevent the Account Users tab from showing
    # inlines = [UserBusinessProfileInline]
    
    # Add a filter to show which accounts a user belongs to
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
