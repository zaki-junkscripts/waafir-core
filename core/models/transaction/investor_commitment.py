from django.db import models
from ..base_model import BaseModel
from .transaction import Transaction

class InvestorCommitment(BaseModel):
    transaction = models.ForeignKey(Transaction, on_delete=models.CASCADE, related_name='commitments')
    investor = models.ForeignKey('core.BusinessProfile', on_delete=models.CASCADE, related_name='commitments')
    amount = models.DecimalField(max_digits=25, decimal_places=2, help_text='Commitment amount (can handle trillions)')

    def __str__(self):
        return f"Commitment of {self.amount} by {self.investor.name}" 