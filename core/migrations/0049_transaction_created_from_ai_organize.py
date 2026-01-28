# Generated manually

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0048_documentartifact_rename_suggestion_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='transaction',
            name='created_from_ai_organize',
            field=models.BooleanField(default=False, help_text='Transaction was created from AI Organize with suggested document structure'),
        ),
    ]
