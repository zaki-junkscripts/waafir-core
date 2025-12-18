# Generated manually for AI Prompt Configuration

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import uuid


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0041_requestlog_enhanced_logging"),
    ]

    operations = [
        migrations.CreateModel(
            name='AIPromptConfig',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('feature', models.CharField(
                    choices=[
                        ('ai_organize', 'AI Organize (Structure Suggestion)'),
                        ('ai_summary', 'AI Summary (Document Summary)'),
                        ('ai_rename', 'AI Rename (Rename Suggestions)')
                    ],
                    help_text='Which AI feature this prompt is for',
                    max_length=50,
                    verbose_name='AI Feature'
                )),
                ('name', models.CharField(
                    help_text='A descriptive name for this prompt version',
                    max_length=255,
                    verbose_name='Prompt Name'
                )),
                ('description', models.TextField(
                    blank=True,
                    help_text='Notes about what this prompt does or changes made',
                    verbose_name='Description'
                )),
                ('system_prompt', models.TextField(
                    help_text="The system prompt that sets the AI's behavior/role",
                    verbose_name='System Prompt'
                )),
                ('user_prompt_template', models.TextField(
                    help_text='The user prompt template. Use placeholders like {stage}, {funding_type}, {documents}, {template} etc.',
                    verbose_name='User Prompt Template'
                )),
                ('status', models.CharField(
                    choices=[
                        ('draft', 'Draft'),
                        ('testing', 'Testing'),
                        ('committed', 'Committed (Active)'),
                        ('archived', 'Archived')
                    ],
                    default='draft',
                    help_text='Current status of this prompt configuration',
                    max_length=20,
                    verbose_name='Status'
                )),
                ('version', models.PositiveIntegerField(
                    default=1,
                    help_text='Version number of this prompt',
                    verbose_name='Version'
                )),
                ('max_tokens', models.PositiveIntegerField(
                    default=500,
                    help_text='Maximum tokens for AI response',
                    verbose_name='Max Tokens'
                )),
                ('temperature', models.FloatField(
                    default=0.2,
                    help_text='AI temperature (0.0-1.0). Lower = more deterministic',
                    verbose_name='Temperature'
                )),
                ('committed_at', models.DateTimeField(
                    blank=True,
                    help_text='When this prompt was committed as active',
                    null=True,
                    verbose_name='Committed At'
                )),
                ('committed_by', models.ForeignKey(
                    blank=True,
                    null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name='committed_prompts',
                    to=settings.AUTH_USER_MODEL,
                    verbose_name='Committed By'
                )),
                ('last_test_at', models.DateTimeField(
                    blank=True,
                    null=True,
                    verbose_name='Last Tested At'
                )),
                ('last_test_result', models.TextField(
                    blank=True,
                    help_text='JSON result of the last test run',
                    verbose_name='Last Test Result'
                )),
                ('last_test_success', models.BooleanField(
                    null=True,
                    verbose_name='Last Test Successful'
                )),
            ],
            options={
                'verbose_name': 'AI Prompt Configuration',
                'verbose_name_plural': 'AI Prompt Configurations',
                'db_table': 'ai_prompt_config',
                'ordering': ['-updated_at'],
            },
        ),
        migrations.AddConstraint(
            model_name='aipromptconfig',
            constraint=models.UniqueConstraint(
                condition=models.Q(('status', 'committed')),
                fields=('feature',),
                name='unique_committed_per_feature'
            ),
        ),
    ]
