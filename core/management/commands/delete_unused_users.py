from django.core.management.base import BaseCommand
from core.models import CustomUser, BusinessProfile, UserBusinessProfile
from django.utils import timezone
from django.db.models import Q, Count
import sys

class Command(BaseCommand):
    help = 'Lists users without business profiles and allows deleting them one by one'

    def handle(self, *args, **options):
        # Find all users without business profiles, excluding staff and superusers
        # Using more detailed query based on model relationships
        users_without_profiles = CustomUser.objects.annotate(
            business_profile_count=Count('user_business_profiles'),
            owned_profile_count=Count('owned_business_profiles')
        ).filter(
            business_profile_count=0,  # No user_business_profiles relationships
            owned_profile_count=0,     # Not an owner of any business profile
            is_staff=False,            # Not staff
            is_superuser=False         # Not superuser
        )
        
        if not users_without_profiles.exists():
            self.stdout.write(self.style.SUCCESS('No users without business profiles found (excluding staff and superusers).'))
            return
            
        # Display count of users without profiles
        count = users_without_profiles.count()
        self.stdout.write(self.style.WARNING(f'Found {count} users without business profiles (excluding staff and superusers):'))
        self.stdout.write('=' * 80)
        
        # Display list of users with more details
        for i, user in enumerate(users_without_profiles, 1):
            days_since_creation = (timezone.now() - user.created_at).days
            last_login_str = user.last_login.strftime("%Y-%m-%d %H:%M") if user.last_login else "Never"
            
            self.stdout.write(
                f'{i}. {user.email} (ID: {user.id})\n'
                f'   Name: {user.first_name} {user.last_name}\n'
                f'   Username: {user.username}\n'
                f'   Created: {user.created_at.strftime("%Y-%m-%d")} ({days_since_creation} days ago)\n'
                f'   Last login: {last_login_str}\n'
                f'   Onboarding completed: {"Yes" if user.is_onboarding_completed else "No"}\n'
                f'   NDA signed: {"Yes" if user.nda_signed else "No"}\n'
            )
        
        self.stdout.write('=' * 80)
        
        # Ask for confirmation to proceed with deletion
        self.stdout.write(self.style.WARNING('Do you want to proceed with deletion? (yes/no): '), ending='')
        answer = input().lower().strip()
        
        if answer != 'yes':
            self.stdout.write(self.style.WARNING('Operation cancelled.'))
            return
            
        # Delete users one by one with confirmation
        deleted_count = 0
        for user in users_without_profiles:
            self.stdout.write(f'Delete user: {user.email}? (yes/no/quit): ', ending='')
            choice = input().lower().strip()
            
            if choice == 'quit':
                self.stdout.write(self.style.WARNING('Operation cancelled.'))
                break
            elif choice == 'yes':
                username = user.username
                email = user.email
                try:
                    user.delete()
                    deleted_count += 1
                    self.stdout.write(self.style.SUCCESS(f'Deleted user: {email} (Username: {username})'))
                except Exception as e:
                    self.stdout.write(self.style.ERROR(f'Error deleting user {email}: {str(e)}'))
            else:
                self.stdout.write(f'Skipped user: {user.email}')
        
        # Final summary
        remaining = CustomUser.objects.annotate(
            business_profile_count=Count('user_business_profiles'),
            owned_profile_count=Count('owned_business_profiles')
        ).filter(
            business_profile_count=0,
            owned_profile_count=0,
            is_staff=False,
            is_superuser=False
        ).count()
        
        self.stdout.write(self.style.SUCCESS(
            f'Operation completed. {deleted_count} users deleted, {remaining} users remaining without business profiles.'
        )) 