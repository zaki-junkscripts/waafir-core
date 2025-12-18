from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import uuid


def default_dict():
    return {}


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0039_update_subscription_plan_nullable"),
    ]

    operations = [
        migrations.CreateModel(
            name='RequestLog',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('request_id', models.UUIDField(db_index=True, default=uuid.uuid4, editable=False)),
                ('correlation_id', models.UUIDField(blank=True, db_index=True, null=True)),
                ('direction', models.CharField(choices=[('inbound', 'Inbound'), ('rag_outbound', 'RAG Outbound')], max_length=32)),
                ('method', models.CharField(blank=True, max_length=16)),
                ('path', models.CharField(blank=True, max_length=512)),
                ('status_code', models.IntegerField(blank=True, null=True)),
                ('duration_ms', models.FloatField(blank=True, null=True)),
                ('ip_address', models.CharField(blank=True, max_length=64)),
                ('query_params', models.JSONField(blank=True, default=default_dict)),
                ('headers', models.JSONField(blank=True, default=default_dict)),
                ('body_preview', models.TextField(blank=True)),
                ('response_preview', models.TextField(blank=True)),
                ('rag_url', models.CharField(blank=True, max_length=512)),
                ('rag_payload_preview', models.TextField(blank=True)),
                ('rag_response_preview', models.TextField(blank=True)),
                ('rag_status_code', models.IntegerField(blank=True, null=True)),
                ('error_message', models.TextField(blank=True)),
                ('user', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'ordering': ('-created_at',),
            },
        ),
    ]
