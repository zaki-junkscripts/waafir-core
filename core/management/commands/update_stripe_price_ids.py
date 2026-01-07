from django.core.management.base import BaseCommand
from core.models import SubscriptionPlan
import logging

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Update Stripe price IDs for production subscription plans'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Show what would be updated without making changes',
        )
        parser.add_argument(
            '--force',
            action='store_true',
            help='Force update even if price IDs already exist for other plans',
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        force = options['force']
        
        # Production Stripe price IDs
        price_updates = {
            'basic': 'price_1Sf3IkDSCPi2pTz9dCaY1EEN',
            'premium': 'price_1Sf3InDSCPi2pTz9fnzlY85S',
            'enterprise': 'price_1Sf3IrDSCPi2pTz9IRULQGtJ',
        }
        
        if dry_run:
            self.stdout.write(self.style.WARNING('DRY RUN MODE - No changes will be made'))
            self.stdout.write('')
        
        updated_count = 0
        skipped_count = 0
        error_count = 0
        
        for plan_name, new_price_id in price_updates.items():
            try:
                # Get the plan by name
                plan = SubscriptionPlan.objects.get(name=plan_name)
                
                old_price_id = plan.stripe_price_id
                
                # Check if price ID is already in use by another plan
                if not force:
                    existing_plan = SubscriptionPlan.objects.filter(
                        stripe_price_id=new_price_id
                    ).exclude(name=plan_name).first()
                    
                    if existing_plan:
                        self.stdout.write(
                            self.style.ERROR(
                                f"❌ {plan_name.capitalize()}: Price ID {new_price_id} "
                                f"is already used by plan '{existing_plan.name}'. "
                                f"Use --force to override."
                            )
                        )
                        error_count += 1
                        continue
                
                # Check if update is needed
                if old_price_id == new_price_id:
                    self.stdout.write(
                        self.style.WARNING(
                            f"⏭️  {plan_name.capitalize()}: Price ID already set to {new_price_id}. Skipping."
                        )
                    )
                    skipped_count += 1
                    continue
                
                # Update the price ID
                if not dry_run:
                    plan.stripe_price_id = new_price_id
                    plan.save(update_fields=['stripe_price_id'])
                    
                    self.stdout.write(
                        self.style.SUCCESS(
                            f"✅ {plan_name.capitalize()}: Updated price ID from "
                            f"{old_price_id} to {new_price_id}"
                        )
                    )
                else:
                    self.stdout.write(
                        self.style.WARNING(
                            f"🔍 {plan_name.capitalize()}: Would update price ID from "
                            f"{old_price_id} to {new_price_id}"
                        )
                    )
                
                updated_count += 1
                
            except SubscriptionPlan.DoesNotExist:
                self.stdout.write(
                    self.style.ERROR(
                        f"❌ {plan_name.capitalize()}: Plan not found in database. "
                        f"Please run 'python manage.py setup_stripe_plans' first."
                    )
                )
                error_count += 1
            except Exception as e:
                self.stdout.write(
                    self.style.ERROR(
                        f"❌ {plan_name.capitalize()}: Error updating price ID: {str(e)}"
                    )
                )
                logger.error(f"Error updating {plan_name} price ID: {str(e)}", exc_info=True)
                error_count += 1
        
        # Summary
        self.stdout.write('')
        self.stdout.write('=' * 60)
        if dry_run:
            self.stdout.write(self.style.WARNING('DRY RUN SUMMARY:'))
        else:
            self.stdout.write(self.style.SUCCESS('UPDATE SUMMARY:'))
        self.stdout.write(f"  Updated: {updated_count}")
        self.stdout.write(f"  Skipped: {skipped_count}")
        self.stdout.write(f"  Errors:  {error_count}")
        self.stdout.write('=' * 60)
        
        if dry_run:
            self.stdout.write('')
            self.stdout.write(
                self.style.WARNING(
                    'This was a dry run. Run without --dry-run to apply changes.'
                )
            )
        elif updated_count > 0:
            self.stdout.write('')
            self.stdout.write(
                self.style.SUCCESS(
                    '✅ Successfully updated Stripe price IDs for production!'
                )
            )

