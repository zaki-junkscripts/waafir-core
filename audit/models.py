from django.db import models
from auditlog.registry import auditlog
from auditlog.models import AuditlogHistoryField, LogEntry
from django.contrib.auth import get_user_model

User = get_user_model()

class AuditMixin(models.Model):
    """
    A mixin to add audit logging capabilities to any model.
    """
    history = AuditlogHistoryField()

    class Meta:
        abstract = True


class LogEntryMaskedEmail(models.Model):
    """
    Stores masked email information for audit log entries.
    """
    log_entry = models.OneToOneField(LogEntry, on_delete=models.CASCADE, related_name='masked_email_info')
    masked_email = models.CharField(max_length=255, null=True, blank=True, help_text='Masked version of the actor\'s email')
    user_name = models.CharField(max_length=255, null=True, blank=True, help_text='Full name of the user')
    created_at = models.DateTimeField(auto_now_add=True)
    organization_id = models.UUIDField(null=True, blank=True, help_text='ID of the organization the user belongs to')

    class Meta:
        db_table = 'audit_logentry_masked_email'
        verbose_name = 'Log Entry Masked Email'
        verbose_name_plural = 'Log Entry Masked Emails'

    def __str__(self):
        if self.user_name:
            return f"{self.user_name} - {self.masked_email}"
        return f"Masked email for log entry {self.log_entry_id}"

# Example of how to register models for auditing:
# from your_app.models import YourModel
# auditlog.register(YourModel)
