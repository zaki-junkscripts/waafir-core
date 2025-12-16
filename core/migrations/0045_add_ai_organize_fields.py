# Generated migration for AI Organize transaction fields

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0044_merge_20251205_1827'),
    ]

    operations = [
        migrations.AddField(
            model_name='transaction',
            name='created_from_ai_organize',
            field=models.BooleanField(default=False, help_text='Transaction was created from AI Organize with suggested document structure'),
        ),
        migrations.AddField(
            model_name='transactiondocument',
            name='suggested_path',
            field=models.CharField(blank=True, help_text='AI-suggested folder path for this document in the transaction', max_length=500, null=True),
        ),
    ]


