"""
Management command to initialize default AI prompt configurations.

Usage:
    python manage.py setup_ai_prompts
"""

from django.core.management.base import BaseCommand
from core.models import AIPromptConfig


class Command(BaseCommand):
    help = 'Initialize default AI prompt configurations for all features'

    def handle(self, *args, **options):
        self.stdout.write('Setting up AI prompts...')
        
        created, updated = AIPromptConfig.create_default_prompts()
        
        msg_parts = []
        if created:
            msg_parts.append(f'Created default prompts for: {", ".join(created)}')
        if updated:
            msg_parts.append(f'Updated token values for: {", ".join(updated)}')
        
        if msg_parts:
            self.stdout.write(
                self.style.SUCCESS(' '.join(msg_parts))
            )
        else:
            self.stdout.write(
                self.style.WARNING('All default prompts already exist and are up to date.')
            )
        
        # Show current status
        self.stdout.write('\nCurrent AI Prompt Configuration:')
        for feature, label in AIPromptConfig.FeatureType.choices:
            active = AIPromptConfig.get_active_prompt(feature)
            if active:
                self.stdout.write(
                    f'  {label}: {active.name} (v{active.version}) - {active.get_status_display()}'
                )
            else:
                self.stdout.write(
                    self.style.WARNING(f'  {label}: No active prompt')
                )

