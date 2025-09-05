from django.core.management.base import BaseCommand
from core.models import UserBusinessProfile, CustomUser

class Command(BaseCommand):
    help = 'Set a user role to editor for a given email'

    def add_arguments(self, parser):
        parser.add_argument('email', type=str, help='Email of the user')

    def handle(self, *args, **options):
        email = options['email']
        try:
            user_profile = UserBusinessProfile.objects.select_related('user').get(
                user__email=email
            )
            user_profile.role = UserBusinessProfile.UserRole.EDITOR
            user_profile.save()
            self.stdout.write(
                self.style.SUCCESS(f'Successfully updated role to editor for user {email}')
            )
        except UserBusinessProfile.DoesNotExist:
            self.stdout.write(
                self.style.ERROR(f'No user profile found for email {email}')
            ) 