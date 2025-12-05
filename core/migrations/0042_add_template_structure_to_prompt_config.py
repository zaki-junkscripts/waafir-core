# Generated manually for adding template_structure field to AIPromptConfig

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0040_ai_prompt_config'),
    ]

    operations = [
        migrations.AddField(
            model_name='aipromptconfig',
            name='template_structure',
            field=models.JSONField(
                blank=True,
                help_text='JSON structure defining the folder hierarchy. Only used for AI Organize. Each leaf node should contain an empty array. Example: {"Corporate Documents": {"Certificate": []}}',
                null=True,
                verbose_name='Folder Template Structure'
            ),
        ),
    ]

