from django.db import migrations

class Migration(migrations.Migration):

    dependencies = [
        ('core', '0006_remove_businessprofile_user_and_more'),
    ]

    operations = [
        migrations.DeleteModel(
            name='UserRole',
        ),
    ] 