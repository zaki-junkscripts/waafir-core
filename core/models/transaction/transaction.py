from django.db import models
from django.conf import settings
from ..base_model import BaseModel

class Transaction(BaseModel):
    TRANSACTION_TYPE_CHOICES = [
        ('EQUITY', 'Equity'),
        ('CONVERTIBLE_DEBT', 'Convertible Debt'),
        ('VENTURE_DEBT', 'Venture Debt'),
        ('SENIOR_DEBT', 'Senior Debt'),
        ('OTHER', 'Other'),
    ]

    CURRENCY_CHOICES = [
        ('USD', 'USD'),
        ('GBP', 'GBP'),
        ('EUR', 'EUR'),
        ('AED', 'AED'),
    ]

    STATUS_CHOICES = [
        ('ACTIVE', 'Active'),
        ('ARCHIVED', 'Archived'),
        ('CLOSED', 'Closed'),
        ('COMPLETED', 'Completed'),
    ]

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='owned_transactions')
    startup = models.ForeignKey('core.BusinessProfile', on_delete=models.CASCADE, related_name='transactions')
    transaction_type = models.CharField(max_length=20, choices=TRANSACTION_TYPE_CHOICES)
    custom_transaction_type = models.CharField(max_length=100, blank=True, null=True)
    currency = models.CharField(max_length=3, choices=CURRENCY_CHOICES)
    target_size = models.DecimalField(max_digits=25, decimal_places=2, help_text='Target size of the transaction (can handle trillions)')
    target_closing_date = models.DateField()
    total_commitment_size = models.DecimalField(max_digits=25, decimal_places=2, default=0, help_text='Total size of all commitments (can handle trillions)')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='ACTIVE')
    # Flag to indicate if this transaction was created from AI Organize
    # When True, documents will be displayed using their suggested_path instead of actual dataroom structure
    created_from_ai_organize = models.BooleanField(default=False, help_text='Transaction was created from AI Organize with suggested document structure')

    def __str__(self):
        return f"Transaction {self.id} - {self.startup.company_name}" 