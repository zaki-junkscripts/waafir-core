from django.contrib import admin

# Custom filters for better display of boolean fields
class IsActiveFilter(admin.SimpleListFilter):
    title = 'Is Active'
    parameter_name = 'is_active'

    def lookups(self, request, model_admin):
        return (
            ('1', 'Active'),
            ('0', 'Inactive'),
        )

    def queryset(self, request, queryset):
        if self.value() == '1':
            return queryset.filter(is_active=True)
        if self.value() == '0':
            return queryset.filter(is_active=False)

class OnboardingCompletedFilter(admin.SimpleListFilter):
    title = 'Onboarding Completed'
    parameter_name = 'is_onboarding_completed'

    def lookups(self, request, model_admin):
        return (
            ('1', 'Completed'),
            ('0', 'Pending'),
        )

    def queryset(self, request, queryset):
        if self.value() == '1':
            return queryset.filter(is_onboarding_completed=True)
        if self.value() == '0':
            return queryset.filter(is_onboarding_completed=False)

class NdaSignedFilter(admin.SimpleListFilter):
    title = 'NDA Signed'
    parameter_name = 'nda_signed'

    def lookups(self, request, model_admin):
        return (
            ('1', 'Signed'),
            ('0', 'Not Signed'),
        )

    def queryset(self, request, queryset):
        if self.value() == '1':
            return queryset.filter(nda_signed=True)
        if self.value() == '0':
            return queryset.filter(nda_signed=False)

class BusinessSegmentFilter(admin.SimpleListFilter):
    title = 'Business Stage'
    parameter_name = 'business_segment'

    def lookups(self, request, model_admin):
        return (
            ('seed', 'Seed'),
            ('early_stage', 'Early Stage'),
            ('growth_stage', 'Growth Stage'),
            ('expansion_stage', 'Expansion Stage'),
        )

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(business_segment=self.value())

class UserProfileTypeFilter(admin.SimpleListFilter):
    title = 'Profile Type'
    parameter_name = 'user_profile_type'

    def lookups(self, request, model_admin):
        return (
            ('investor', 'Investor'),
            ('startup', 'Startup'),
        )

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(user_profile_type=self.value())

class BusinessProfileUserProfileTypeFilter(admin.SimpleListFilter):
    title = 'Organization Type'
    parameter_name = 'business_profile__user_profile_type'

    def lookups(self, request, model_admin):
        return (
            ('investor', 'Investor'),
            ('startup', 'Startup'),
        )

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(business_profile__user_profile_type=self.value()) 