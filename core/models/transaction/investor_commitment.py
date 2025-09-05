from django.db import models
from ..base_model import BaseModel
from .transaction import Transaction
from django.db.models import Sum
from decimal import Decimal

class InvestorCommitment(BaseModel):
    transaction = models.ForeignKey(Transaction, on_delete=models.CASCADE, related_name='commitments')
    investor = models.ForeignKey('core.BusinessProfile', on_delete=models.CASCADE, related_name='commitments')
    amount = models.DecimalField(max_digits=25, decimal_places=2, help_text='Commitment amount (can handle trillions)')
    commitment_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True, null=True)

    def __str__(self):
        return f"Commitment of {self.amount} by {self.investor.company_name}"
    
    def save(self, *args, **kwargs):
        """Override save method to update transaction total_commitment_size"""
        super().save(*args, **kwargs)
        self._update_transaction_total()
    
    def delete(self, *args, **kwargs):
        """Override delete method to update transaction total_commitment_size"""
        transaction = self.transaction
        super().delete(*args, **kwargs)
        self._update_transaction_total(transaction)
    
    def _update_transaction_total(self, transaction=None):
        """Helper method to update the transaction's total commitment size"""
        transaction = transaction or self.transaction
        
        # Calculate total from all commitments
        total = transaction.commitments.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
        
        # Update transaction
        transaction.total_commitment_size = total
        transaction.save(update_fields=['total_commitment_size']) 