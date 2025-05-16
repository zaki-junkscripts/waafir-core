import uuid
from django.db import models
from django.core.exceptions import ValidationError
from .base_model import BaseModel
from .business_profile import BusinessProfile
from django.template.defaultfilters import filesizeformat


class Dataroom(BaseModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255)
    business_profile = models.OneToOneField(
        BusinessProfile, 
        on_delete=models.CASCADE,
        related_name='dataroom'
    )
    
    # Storage limit in bytes (default: 10GB)
    storage_limit = models.BigIntegerField(
        default=10737418240,  # 10GB in bytes (10 * 1024 * 1024 * 1024)
        help_text="Maximum storage limit for this dataroom (default: 10GB = 10,737,418,240 bytes). This value is stored in bytes but can be set in GB through the admin interface."
    )
    
    # Maximum file size in bytes (default: 10MB)
    max_file_size = models.BigIntegerField(
        default=10485760,  # 10MB in bytes (10 * 1024 * 1024)
        help_text="Maximum size for individual files in this dataroom (default: 10MB = 10,485,760 bytes). This value is stored in bytes but can be set in MB through the admin interface."
    )
    
    # Security configurations
    enable_secure_overlay = models.BooleanField(default=True, help_text="Enable secure overlay when switching windows/tabs")
    disable_right_click = models.BooleanField(default=True, help_text="Disable right-click context menu")
    disable_left_click = models.BooleanField(default=True, help_text="Disable left-click interactions")

    class Meta:
        db_table = 'datarooms'

    def __str__(self):
        return self.name
        
    def clean(self):
        """Validate that max_file_size doesn't exceed storage_limit"""
        super().clean()
        if self.max_file_size > self.storage_limit:
            raise ValidationError({
                'max_file_size': "Maximum file size cannot exceed the storage limit.",
                'storage_limit': "Storage limit must be greater than or equal to the maximum file size."
            })
        
    @property
    def used_storage(self):
        """Calculate total used storage in bytes"""
        from django.db.models import Sum
        total_size = self.documents.filter(archived=False).aggregate(
            total=Sum('size')
        )['total'] or 0
        return total_size
        
    @property
    def storage_percentage(self):
        """Calculate percentage of storage used"""
        if self.storage_limit <= 0:
            return 100  # Prevent division by zero
        return min(100, (self.used_storage / self.storage_limit) * 100)
        
    @property
    def has_storage_available(self):
        """Check if there's storage available"""
        return self.used_storage < self.storage_limit
        
    @property
    def used_storage_formatted(self):
        """Return human-readable used storage"""
        return filesizeformat(self.used_storage)
        
    @property
    def storage_limit_formatted(self):
        """Return human-readable storage limit"""
        return filesizeformat(self.storage_limit)
        
    @property
    def used_storage_gb(self):
        """Return used storage in MB if less than 1 GB, otherwise in GB, both with 2 decimal places"""
        gb_value = self.used_storage / (1024 * 1024 * 1024)
        if gb_value < 1:
            mb_value = self.used_storage / (1024 * 1024)
            return f"{mb_value:.2f} MB"
        return f"{gb_value:.2f} GB"
        
    @property
    def storage_limit_gb(self):
        """Return storage limit in GB with 2 decimal places"""
        gb_value = self.storage_limit / (1024 * 1024 * 1024)
        if gb_value < 0.01:
            mb_value = self.storage_limit / (1024 * 1024)
            return f"{mb_value:.2f} MB"
        return f"{gb_value:.2f} GB"
        
    @property
    def max_file_size_formatted(self):
        """Return human-readable maximum file size"""
        return filesizeformat(self.max_file_size)
        
    @property
    def max_file_size_mb(self):
        """Return max file size in MB with 2 decimal places"""
        mb_value = self.max_file_size / (1024 * 1024)
        return round(mb_value, 2) 