"""
Management command to update max_tokens for existing AI prompts.
This updates ALL prompts regardless of status.
"""
from django.core.management.base import BaseCommand
from core.models import AIPromptConfig


class Command(BaseCommand):
    help = 'Update max_tokens for ALL existing AI prompts to new defaults'

    def handle(self, *args, **options):
        # Update AI Organize prompts (ALL of them)
        organize_prompts = AIPromptConfig.objects.filter(feature=AIPromptConfig.FeatureType.AI_ORGANIZE)
        updated_organize = organize_prompts.update(max_tokens=4000)
        self.stdout.write(
            self.style.SUCCESS(f'Updated {updated_organize} AI Organize prompt(s) to 4000 tokens')
        )

        # Update AI Summary prompts (ALL of them)
        summary_prompts = AIPromptConfig.objects.filter(feature=AIPromptConfig.FeatureType.AI_SUMMARY)
        updated_summary = summary_prompts.update(max_tokens=2000)
        self.stdout.write(
            self.style.SUCCESS(f'Updated {updated_summary} AI Summary prompt(s) to 2000 tokens')
        )

        # Update AI Rename prompts (ALL of them)
        rename_prompts = AIPromptConfig.objects.filter(feature=AIPromptConfig.FeatureType.AI_RENAME)
        updated_rename = rename_prompts.update(max_tokens=2000)
        self.stdout.write(
            self.style.SUCCESS(f'Updated {updated_rename} AI Rename prompt(s) to 2000 tokens')
        )

        total = updated_organize + updated_summary + updated_rename
        self.stdout.write(
            self.style.SUCCESS(f'\nTotal prompts updated: {total}')
        )
        
        if total == 0:
            self.stdout.write(
                self.style.WARNING('No prompts found to update. Make sure prompts exist in the database.')
            )

