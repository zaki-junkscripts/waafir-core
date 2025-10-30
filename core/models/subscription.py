from django.db import models
from django.conf import settings
from .base_model import BaseModel
import uuid
import logging

logger = logging.getLogger(__name__)

# Constants
UNLIMITED = -1  # Represents unlimited value

class SubscriptionPlan(BaseModel):
    """Stripe subscription plans configuration"""
    PLAN_CHOICES = [
        ('basic', 'Basic'),
        ('premium', 'Premium'), 
        ('enterprise', 'Enterprise'),
    ]
    
    name = models.CharField(max_length=50, choices=PLAN_CHOICES, unique=True)
    stripe_price_id = models.CharField(max_length=255, unique=True)
    
    # Plan limits
    storage_limit_gb = models.IntegerField(help_text="Storage limit in GB")
    bandwidth_limit_gb = models.IntegerField(help_text="Bandwidth limit in GB")
    max_transactions = models.IntegerField(help_text="Maximum transactions allowed (UNLIMITED for unlimited)")
    max_users = models.IntegerField(help_text="Maximum users allowed (UNLIMITED for unlimited)")
    max_file_size_mb = models.IntegerField(help_text="Maximum file size in MB")
    
    # Pricing
    monthly_price = models.DecimalField(max_digits=10, decimal_places=2)
    annual_price = models.DecimalField(max_digits=10, decimal_places=2)
    
    is_active = models.BooleanField(default=True)
    
    class Meta:
        db_table = 'subscription_plans'
        verbose_name = 'Subscription Plan'
        verbose_name_plural = 'Subscription Plans'
    
    def __str__(self):
        return f"{self.get_name_display()} - ${self.monthly_price}/month"
    
    @property
    def storage_limit_bytes(self):
        """Convert GB to bytes"""
        return self.storage_limit_gb * 1024 * 1024 * 1024
    
    @property
    def bandwidth_limit_bytes(self):
        """Convert GB to bytes"""
        return self.bandwidth_limit_gb * 1024 * 1024 * 1024
    
    @property
    def max_file_size_bytes(self):
        """Convert MB to bytes"""
        return self.max_file_size_mb * 1024 * 1024
    
    @property
    def is_unlimited_transactions(self):
        """Check if transactions are unlimited"""
        return self.max_transactions == UNLIMITED
    
    @property
    def is_unlimited_users(self):
        """Check if users are unlimited"""
        return self.max_users == UNLIMITED

class Subscription(BaseModel):
    """User subscription information synced from Stripe"""
    business_profile = models.OneToOneField(
        'core.BusinessProfile', 
        on_delete=models.CASCADE,
        related_name='subscription'
    )
    
    # Stripe fields
    stripe_customer_id = models.CharField(max_length=255, unique=True)
    stripe_subscription_id = models.CharField(max_length=255, unique=True, null=True, blank=True)
    stripe_price_id = models.CharField(max_length=255)
    
    # Subscription details
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.PROTECT, null=True, blank=True)
    status = models.CharField(max_length=50)  # active, canceled, past_due, etc.
    current_period_start = models.DateTimeField()
    current_period_end = models.DateTimeField()
    
    # Trial information
    trial_start = models.DateTimeField(null=True, blank=True)
    trial_end = models.DateTimeField(null=True, blank=True)
    
    # Usage tracking
    storage_used_bytes = models.BigIntegerField(default=0)
    bandwidth_used_bytes = models.BigIntegerField(default=0)
    transactions_count = models.IntegerField(default=0)
    users_count = models.IntegerField(default=0)
    
    # Reset tracking
    last_usage_reset = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'subscriptions'
        verbose_name = 'Subscription'
        verbose_name_plural = 'Subscriptions'
    
    def __str__(self):
        plan_name = self.plan.name if self.plan else 'investor'
        return f"{self.business_profile.company_name} - {plan_name}"
    
    @property
    def is_active(self):
        """Check if subscription is active"""
        return self.status in ['active', 'trialing']
    
    @property
    def is_trial_active(self):
        """Check if trial is still active"""
        if not self.trial_end:
            return False
        from django.utils import timezone
        return timezone.now() < self.trial_end
    
    @property
    def storage_limit_bytes(self):
        """Get storage limit in bytes"""
        if self.plan:
            return self.plan.storage_limit_bytes
        # Investor default: 1GB
        return 1 * 1024 * 1024 * 1024
    
    @property
    def max_file_size_bytes(self):
        """Get max file size in bytes"""
        if self.plan:
            return self.plan.max_file_size_bytes
        # Investor default: 10MB
        return 10 * 1024 * 1024
    
    @property
    def storage_percentage(self):
        """Calculate storage usage percentage"""
        if self.storage_limit_bytes <= 0:
            return 100
        return min(100, (self.storage_used_bytes / self.storage_limit_bytes) * 100)
    
    @property
    def storage_used_gb(self):
        """Get used storage in GB"""
        return round(self.storage_used_bytes / (1024 * 1024 * 1024), 2)
    
    @property
    def bandwidth_used_gb(self):
        """Get used bandwidth in GB"""
        return round(self.bandwidth_used_bytes / (1024 * 1024 * 1024), 2)
    
    @property
    def bandwidth_percentage(self):
        """Calculate bandwidth usage percentage"""
        if self.plan and self.plan.bandwidth_limit_gb <= 0:
            return 0
        # Investor default: 5GB
        limit_gb = self.plan.bandwidth_limit_gb if self.plan else 5
        return min(100, (self.bandwidth_used_gb / limit_gb) * 100)
    
    @property
    def users_percentage(self):
        """Calculate users usage percentage"""
        if not self.plan or self.plan.max_users == UNLIMITED:  # Unlimited or investor
            return 0
        return min(100, (self.users_count / self.plan.max_users) * 100)
    
    @property
    def transactions_percentage(self):
        """Calculate transactions usage percentage"""
        if not self.plan or self.plan.max_transactions == UNLIMITED:  # Unlimited or investor
            return 0
        return min(100, (self.transactions_count / self.plan.max_transactions) * 100)
    
    def can_upload_file(self, file_size):
        """Check if file upload is allowed"""
        if not self.is_active and not self.is_trial_active:
            return False, "Subscription expired"
        
        if file_size > self.max_file_size_bytes:
            max_mb = self.max_file_size_bytes // (1024 * 1024)
            return False, f"File size exceeds limit of {max_mb}MB"
        
        return True, "Upload allowed"
    
    def can_add_storage(self, additional_bytes):
        """Check if additional storage is allowed"""
        if not self.is_active and not self.is_trial_active:
            return False, "Subscription expired"
        
        if (self.storage_used_bytes + additional_bytes) > self.storage_limit_bytes:
            limit_gb = self.storage_limit_bytes // (1024 * 1024 * 1024)
            return False, f"Upload would exceed storage limit of {limit_gb}GB"
        
        return True, "Storage available"
    
    def can_add_user(self):
        """Check if additional user can be added"""
        if not self.is_active and not self.is_trial_active:
            return False, "Subscription expired"
        
        # Investors always have unlimited users
        if not self.plan or self.plan.is_unlimited_users:
            return True, "Unlimited users"
        
        # Use live count from database, not stored users_count field
        current_user_count = self.business_profile.user_profiles.all().count()
        
        if current_user_count >= self.plan.max_users:
            return False, f"User limit reached ({self.plan.max_users} users)"
        
        return True, "User can be added"
    
    def can_add_transaction(self):
        """Check if additional transaction can be added"""
        if not self.is_active and not self.is_trial_active:
            return False, "Subscription expired"
        
        # Investors always have unlimited transactions
        if not self.plan or self.plan.is_unlimited_transactions:
            return True, "Unlimited transactions"
        
        # Use live count from database, not stored transactions_count field
        from .transaction.transaction import Transaction
        current_transaction_count = Transaction.objects.filter(
            startup=self.business_profile,
            status__in=['ACTIVE', 'COMPLETED']
        ).count()
        
        if current_transaction_count >= self.plan.max_transactions:
            return False, f"Transaction limit reached ({self.plan.max_transactions} transactions)"
        
        return True, "Transaction can be added"
    
    def update_usage(self, action, amount_bytes=0, metadata=None):
        """
        Update usage statistics
        
        Business rules:
        - Bandwidth is ONLY tracked for outbound traffic (downloads)
        - Inbound bandwidth (uploads) is not restricted to encourage data room usage
        - User limits only apply to startup users; investors are always unlimited
        """
        if metadata is None:
            metadata = {}
        
        # Update counters based on action
        if action == 'file_upload':
            # Track storage only (uploads don't count toward bandwidth limit)
            self.storage_used_bytes += amount_bytes
        elif action == 'file_download':
            # Track outbound bandwidth (downloads only)
            self.bandwidth_used_bytes += amount_bytes
        elif action == 'user_added':
            # Only count startup users, not investors
            # Check if the business profile is a startup
            if hasattr(self, 'business_profile') and self.business_profile:
                # Only increment if this is a startup profile
                if self.business_profile.is_startup():
                    self.users_count += 1
        elif action == 'user_removed':
            # Only decrement for startup users
            if hasattr(self, 'business_profile') and self.business_profile:
                if self.business_profile.is_startup():
                    self.users_count = max(0, self.users_count - 1)
        elif action == 'transaction_created':
            self.transactions_count += 1
        elif action == 'transaction_deleted':
            self.transactions_count = max(0, self.transactions_count - 1)
        elif action == 'file_deleted':
            self.storage_used_bytes = max(0, self.storage_used_bytes - amount_bytes)
        
        self.save(update_fields=[
            'storage_used_bytes', 'bandwidth_used_bytes', 
            'transactions_count', 'users_count'
        ])
        
        # Log usage
        UsageLog.objects.create(
            subscription=self,
            action=action,
            amount_bytes=amount_bytes,
            metadata=metadata
        )

class UsageLog(BaseModel):
    """Track usage changes for billing and analytics"""
    subscription = models.ForeignKey(Subscription, on_delete=models.CASCADE, related_name='usage_logs')
    action = models.CharField(max_length=50)  # upload, download, user_added, transaction_created
    amount_bytes = models.BigIntegerField(default=0)
    metadata = models.JSONField(default=dict)
    
    class Meta:
        db_table = 'usage_logs'
        verbose_name = 'Usage Log'
        verbose_name_plural = 'Usage Logs'
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.subscription.business_profile.company_name} - {self.action}"
