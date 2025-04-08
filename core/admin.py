from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models.custom_user import CustomUser
from .models.business_profile import BusinessProfile
from .models.user_business_profile import UserBusinessProfile
# Adjust import paths as needed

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
class CustomUserWithBusinessAdmin(CustomUserAdmin):
    inlines = [UserBusinessProfileInline]
    
    # Add a filter to show which accounts a user belongs to
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.prefetch_related('user_business_profiles__business_profile')

# Register the models with the admin site
admin.site.register(CustomUser, CustomUserWithBusinessAdmin)
admin.site.register(BusinessProfile, BusinessProfileAdmin, verbose_name="Account", verbose_name_plural="Accounts")

# Update the Jazzmin settings in settings.py to rename "Business Profiles" to "Accounts"
# This will be added to the JAZZMIN_SETTINGS dictionary
"""
"icons": {
    "auth": "fas fa-users-cog",
    "auth.user": "fas fa-user",
    "core.CustomUser": "fas fa-user",
    "core.BusinessProfile": "fas fa-building",  # Add an icon for accounts
},
"verbose_app_names": {
    "core": "Organization",
},
"verbose_model_names": {
    "businessprofile": "Account",
},
"""