from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0039_requestlog'),
    ]

    operations = [
        # Update direction choices
        migrations.AlterField(
            model_name='requestlog',
            name='direction',
            field=models.CharField(
                choices=[('inbound', 'Inbound HTTP Request'), ('ai_call', 'AI/ML API Call')],
                max_length=32,
            ),
        ),
        
        # Add action_type field
        migrations.AddField(
            model_name='requestlog',
            name='action_type',
            field=models.CharField(
                choices=[
                    ('view', 'View'),
                    ('create', 'Create'),
                    ('update', 'Update'),
                    ('delete', 'Delete'),
                    ('upload', 'Upload'),
                    ('download', 'Download'),
                    ('search', 'Search'),
                    ('auth', 'Authentication'),
                    ('ai_organize', 'AI Organize'),
                    ('ai_summary', 'AI Summary'),
                    ('ai_search', 'AI Search'),
                    ('ai_translate', 'AI Translate'),
                    ('other', 'Other'),
                ],
                db_index=True,
                default='other',
                max_length=32,
            ),
        ),
        
        # Add context fields
        migrations.AddField(
            model_name='requestlog',
            name='organization_id',
            field=models.UUIDField(blank=True, db_index=True, null=True),
        ),
        migrations.AddField(
            model_name='requestlog',
            name='dataroom_id',
            field=models.UUIDField(blank=True, db_index=True, null=True),
        ),
        migrations.AddField(
            model_name='requestlog',
            name='endpoint_name',
            field=models.CharField(blank=True, max_length=128),
        ),
        
        # Add AI-specific fields (replacing old RAG fields)
        migrations.AddField(
            model_name='requestlog',
            name='ai_endpoint',
            field=models.CharField(blank=True, max_length=512),
        ),
        migrations.AddField(
            model_name='requestlog',
            name='ai_model_payload',
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name='requestlog',
            name='ai_response',
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name='requestlog',
            name='ai_status_code',
            field=models.IntegerField(blank=True, null=True),
        ),
        
        # Migrate data from old RAG fields to new AI fields
        migrations.RunSQL(
            sql="""
                UPDATE core_requestlog 
                SET 
                    ai_endpoint = rag_url,
                    ai_model_payload = rag_payload_preview,
                    ai_response = rag_response_preview,
                    ai_status_code = rag_status_code,
                    direction = CASE 
                        WHEN direction = 'rag_outbound' THEN 'ai_call' 
                        ELSE direction 
                    END,
                    action_type = CASE 
                        WHEN direction = 'rag_outbound' THEN 'ai_organize' 
                        ELSE 'other' 
                    END
                WHERE rag_url != '' OR direction = 'rag_outbound';
            """,
            reverse_sql="""
                UPDATE core_requestlog 
                SET 
                    rag_url = ai_endpoint,
                    rag_payload_preview = ai_model_payload,
                    rag_response_preview = ai_response,
                    rag_status_code = ai_status_code,
                    direction = CASE 
                        WHEN direction = 'ai_call' THEN 'rag_outbound' 
                        ELSE direction 
                    END
                WHERE ai_endpoint != '' OR direction = 'ai_call';
            """,
        ),
        
        # Remove old RAG fields
        migrations.RemoveField(
            model_name='requestlog',
            name='rag_url',
        ),
        migrations.RemoveField(
            model_name='requestlog',
            name='rag_payload_preview',
        ),
        migrations.RemoveField(
            model_name='requestlog',
            name='rag_response_preview',
        ),
        migrations.RemoveField(
            model_name='requestlog',
            name='rag_status_code',
        ),
    ]



