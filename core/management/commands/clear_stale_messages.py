from django.core.management.base import BaseCommand
from django.contrib.sessions.models import Session
from django.utils import timezone
import json


class Command(BaseCommand):
    help = 'Clear stale message data from all sessions'

    def add_arguments(self, parser):
        parser.add_argument(
            '--expired-only',
            action='store_true',
            help='Only clear messages from expired sessions',
        )

    def handle(self, *args, **options):
        sessions_updated = 0
        sessions_deleted = 0
        
        # Get all sessions
        sessions = Session.objects.all()
        
        if options['expired_only']:
            sessions = sessions.filter(expire_date__lt=timezone.now())
            self.stdout.write('Processing expired sessions only...')
        else:
            self.stdout.write('Processing all sessions...')
        
        for session in sessions:
            try:
                session_data = session.get_decoded()
                
                # Check if session has message data
                has_messages = '_messages' in session_data
                
                if has_messages:
                    if options['expired_only']:
                        # Delete expired sessions entirely
                        session.delete()
                        sessions_deleted += 1
                    else:
                        # Clear message data from active sessions
                        del session_data['_messages']
                        session.session_data = session.encode(session_data)
                        session.save()
                        sessions_updated += 1
                        
            except Exception as e:
                self.stdout.write(
                    self.style.WARNING(f'Error processing session {session.session_key}: {e}')
                )
                continue
        
        if options['expired_only']:
            self.stdout.write(
                self.style.SUCCESS(f'Successfully deleted {sessions_deleted} expired sessions with messages.')
            )
        else:
            self.stdout.write(
                self.style.SUCCESS(f'Successfully cleared messages from {sessions_updated} sessions.')
            )
            
        # Also provide cleanup for expired sessions regardless
        expired_sessions = Session.objects.filter(expire_date__lt=timezone.now())
        expired_count = expired_sessions.count()
        if expired_count > 0:
            expired_sessions.delete()
            self.stdout.write(
                self.style.SUCCESS(f'Also cleaned up {expired_count} expired sessions.')
            ) 