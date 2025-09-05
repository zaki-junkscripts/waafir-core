from django.db import models
from django.utils import timezone
import uuid

class CompanyInvitation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    business_profile = models.ForeignKey('core.BusinessProfile', on_delete=models.CASCADE, related_name='invitations')
    invited_by = models.ForeignKey('core.CustomUser', on_delete=models.CASCADE, related_name='sent_invitations')
    email = models.EmailField()
    token = models.UUIDField(default=uuid.uuid4, unique=True)
    is_accepted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)
    role = models.CharField(max_length=100, default='viewer')

    class Meta:
        db_table = 'company_invitations'
        indexes = [
            models.Index(fields=['token']),
            models.Index(fields=['email']),
        ]

    def __str__(self):
        return f"Invitation to {self.business_profile.company_name} for {self.email}"

    def save(self, *args, **kwargs):
        # Set expiration to 7 days from creation if not set
        if not self.expires_at:
            self.expires_at = timezone.now() + timezone.timedelta(days=7)
        super().save(*args, **kwargs)

    @property
    def is_expired(self):
        return timezone.now() > self.expires_at

    @property
    def is_valid(self):
        return not self.is_accepted and not self.is_expired 