from django.db import models
from django.conf import settings
from ..base_model import BaseModel
from .transaction import Transaction

class TransactionAccess(BaseModel):
    transaction = models.ForeignKey(Transaction, on_delete=models.CASCADE, related_name='access_permissions')
    investor = models.ForeignKey('core.BusinessProfile', on_delete=models.CASCADE, related_name='transaction_access', null=True, blank=True)
    email = models.EmailField(null=True, blank=True)
    invitation_token = models.CharField(max_length=255, null=True, blank=True)
    invitation_accepted = models.BooleanField(default=False)
    granted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='granted_transaction_access', null=True, blank=True)
    can_view = models.BooleanField(default=True)
    can_download = models.BooleanField(default=False)
    can_edit = models.BooleanField(default=False)

    class Meta:
        verbose_name_plural = "Transaction Access"
        unique_together = ('transaction', 'email')

    def __str__(self):
        if self.investor:
            return f"Access for {self.investor.company_name} on Transaction {self.transaction.id}"
        return f"Pending invitation for {self.email} on Transaction {self.transaction.id}" 