from rest_framework import serializers
from core.models import Transaction

class TransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Transaction
        fields = [
            'id',
            'startup',
            'transaction_type',
            'custom_transaction_type',
            'currency',
            'target_size',
            'target_closing_date',
            'total_commitment_size',
            'status',
            'created_at',
            'updated_at'
        ]
        read_only_fields = ['owner', 'total_commitment_size'] 