from django.db import models
from ..base_model import BaseModel
from .transaction import Transaction

class TransactionAccess(BaseModel):
    transaction = models.ForeignKey(Transaction, on_delete=models.CASCADE, related_name='access_permissions')
    investor = models.ForeignKey('core.BusinessProfile', on_delete=models.CASCADE, related_name='transaction_access')
    can_view = models.BooleanField(default=True)
    can_download = models.BooleanField(default=False)
    can_edit = models.BooleanField(default=False)

    class Meta:
        verbose_name_plural = "Transaction Access"

    def __str__(self):
        return f"Access for {self.investor.name} on Transaction {self.transaction.id}" 