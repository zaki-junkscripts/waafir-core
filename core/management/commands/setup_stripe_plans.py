from django.core.management.base import BaseCommand
from core.models import SubscriptionPlan, UNLIMITED

class Command(BaseCommand):
    help = 'Setup default Stripe subscription plans'

    def handle(self, *args, **options):
        plans = [
            {
                'name': 'basic',
                'stripe_price_id': 'price_1SMmFeDSCPi2pTz9LTmBe4xK',
                'storage_limit_gb': 2,
                'bandwidth_limit_gb': 10,
                'max_transactions': 1,
                'max_users': 3,
                'max_file_size_mb': 100,
                'monthly_price': 29.00,
                'annual_price': 290.00,
            },
            {
                'name': 'premium',
                'stripe_price_id': 'price_1SMmG3DSCPi2pTz9hRHcLFF8',
                'storage_limit_gb': 25,
                'bandwidth_limit_gb': 100,
                'max_transactions': 5,
                'max_users': 25,
                'max_file_size_mb': 1024,
                'monthly_price': 99.00,
                'annual_price': 990.00,
            },
            {
                'name': 'enterprise',
                'stripe_price_id': 'price_1SMmGLDSCPi2pTz9uqiAggEk',
                'storage_limit_gb': 100,
                'bandwidth_limit_gb': 500,
                'max_transactions': UNLIMITED,  # Unlimited
                'max_users': UNLIMITED,  # Unlimited
                'max_file_size_mb': 5120,
                'monthly_price': 299.00,
                'annual_price': 2990.00,
            },
        ]
        
        for plan_data in plans:
            plan, created = SubscriptionPlan.objects.get_or_create(
                name=plan_data['name'],
                defaults=plan_data
            )
            if created:
                self.stdout.write(
                    self.style.SUCCESS(f"Created plan: {plan.name}")
                )
            else:
                self.stdout.write(
                    self.style.WARNING(f"Plan already exists: {plan.name}")
                )
        
        self.stdout.write(
            self.style.SUCCESS('Successfully setup Stripe subscription plans')
        )
