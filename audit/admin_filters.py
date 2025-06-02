from django.contrib import admin
from django.contrib.admin import DateFieldListFilter
from django.utils import timezone
from datetime import datetime, timedelta
from django.utils.translation import gettext_lazy as _

class DateRangeFilter(DateFieldListFilter):
    title = 'Time Period'
    parameter_name = 'created_at'
    
    def __init__(self, field, request, params, model, model_admin, field_path):
        super().__init__(field, request, params, model, model_admin, field_path)
        
        # Get today's date
        now = timezone.now()
        
        # Generate the list of links that will be displayed
        self.links = (
            (_('Any date'), {}),
            (_('Today'), {
                self.lookup_kwarg_since: str(now.date()),
            }),
            (_('Last 7 days'), {
                self.lookup_kwarg_since: str((now - timedelta(days=7)).date()),
            }),
            (_('Last 30 days'), {
                self.lookup_kwarg_since: str((now - timedelta(days=30)).date()),
            }),
            (_('This month'), {
                self.lookup_kwarg_since: str(now.replace(day=1).date()),
            }),
            (_('This year'), {
                self.lookup_kwarg_since: str(now.replace(month=1, day=1).date()),
            }),
        )

class ActionFilter(admin.SimpleListFilter):
    title = 'Action'
    parameter_name = 'action'

    def lookups(self, request, model_admin):
        return (
            ('0', 'Create'),
            ('1', 'Update'),
            ('2', 'Delete'),
            ('3', 'Access'),
        )

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(action=self.value())

class ResourceTypeFilter(admin.SimpleListFilter):
    title = 'Resource Type'
    parameter_name = 'content_type__model'

    def lookups(self, request, model_admin):
        return (
            ('customuser', 'User'),
            ('businessprofile', 'Organization'),
            ('userbusinessprofile', 'Organization User'),
            ('document', 'Document'),
            ('documentversion', 'Document Version'),
            ('transaction', 'Transaction'),
            ('kycamlprofile', 'KYC/AML Profile'),
            ('dataroom', 'Dataroom'),
        )

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(content_type__model=self.value()) 