from django.core.management.base import BaseCommand
from django.core.cache import cache
from core.models import Transaction, TransactionAccess
import logging

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Clear permission caches for transactions'

    def add_arguments(self, parser):
        parser.add_argument(
            '--transaction-id',
            type=str,
            help='Clear caches for a specific transaction ID'
        )
        parser.add_argument(
            '--all',
            action='store_true',
            help='Clear all permission caches for all transactions'
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Show what would be cleared without actually clearing'
        )

    def handle(self, *args, **options):
        transaction_id = options.get('transaction_id')
        clear_all = options.get('all')
        dry_run = options.get('dry_run')

        if not transaction_id and not clear_all:
            self.stdout.write(
                self.style.ERROR('Please specify either --transaction-id or --all')
            )
            return

        if transaction_id:
            try:
                transaction = Transaction.objects.get(id=transaction_id)
                self.clear_transaction_caches(transaction, dry_run)
            except Transaction.DoesNotExist:
                self.stdout.write(
                    self.style.ERROR(f'Transaction {transaction_id} not found')
                )
        elif clear_all:
            transactions = Transaction.objects.all()
            self.stdout.write(f'Clearing caches for {transactions.count()} transactions...')
            for transaction in transactions:
                self.clear_transaction_caches(transaction, dry_run)

    def clear_transaction_caches(self, transaction, dry_run=False):
        """Clear all permission caches for a specific transaction"""
        self.stdout.write(f'Processing transaction: {transaction.id} ({transaction.startup.company_name})')
        
        # Get all investor access records for this transaction
        access_records = TransactionAccess.objects.filter(transaction=transaction)
        
        if not access_records.exists():
            self.stdout.write('  No investor access records found')
            return

        cleared_count = 0
        
        for access in access_records:
            if dry_run:
                self.stdout.write(f'  Would clear caches for investor: {access.investor.company_name if access.investor else access.email}')
            else:
                # Use the new method to clear all caches
                access.force_clear_all_caches()
                self.stdout.write(f'  Cleared caches for investor: {access.investor.company_name if access.investor else access.email}')
                cleared_count += 1

        if not dry_run:
            self.stdout.write(
                self.style.SUCCESS(f'Cleared caches for {cleared_count} investor access records')
            )
        else:
            self.stdout.write(f'Would clear caches for {access_records.count()} investor access records') 