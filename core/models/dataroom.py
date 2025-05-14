import uuid
from django.db import models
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
    
    # Security configurations
    enable_secure_overlay = models.BooleanField(default=True, help_text="Enable secure overlay when switching windows/tabs")
    disable_right_click = models.BooleanField(default=True, help_text="Disable right-click context menu")
    disable_left_click = models.BooleanField(default=True, help_text="Disable left-click interactions")

    class Meta:
        db_table = 'datarooms'

    def __str__(self):
        return self.name
        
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
        """Return used storage in GB with 2 decimal places"""
        gb_value = self.used_storage / (1024 * 1024 * 1024)
        return round(gb_value, 2)
        
    @property
    def storage_limit_gb(self):
        """Return storage limit in GB with 2 decimal places"""
        gb_value = self.storage_limit / (1024 * 1024 * 1024)
        return round(gb_value, 2) 