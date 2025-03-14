from django.db import models
from auditlog.registry import auditlog
from auditlog.models import AuditlogHistoryField
from django.contrib.auth import get_user_model

User = get_user_model()

class AuditMixin(models.Model):
    """
    A mixin to add audit logging capabilities to any model.
    """
    history = AuditlogHistoryField()

    class Meta:
        abstract = True

# Example of how to register models for auditing:
# from your_app.models import YourModel
# auditlog.register(YourModel)
