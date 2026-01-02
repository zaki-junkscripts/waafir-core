# Generated migration for adding business_profile to Favorite model
# This migration safely handles existing data by:
# 1. Adding the field as nullable
# 2. Populating existing records from document.dataroom.business_profile
# 3. Making the field non-nullable
# 4. Updating unique_together constraint

from django.db import migrations, models
import django.db.models.deletion


def populate_business_profile_for_existing_favorites(apps, schema_editor):
    """
    Populate business_profile for existing Favorite records.
    Derives business_profile from document.dataroom.business_profile
    """
    Favorite = apps.get_model('core', 'Favorite')
    Document = apps.get_model('core', 'Document')
    
    # Get all favorites that don't have a business_profile
    favorites = Favorite.objects.filter(business_profile__isnull=True).select_related('document__dataroom__business_profile')
    
    updated_count = 0
    deleted_count = 0
    
    for favorite in favorites:
        try:
            # Get business_profile from document's dataroom
            business_profile = favorite.document.dataroom.business_profile
            favorite.business_profile = business_profile
            favorite.save()
            updated_count += 1
        except Exception as e:
            # If document or dataroom doesn't exist, delete the orphaned favorite
            # This handles edge cases where data might be inconsistent
            print(f"Warning: Could not populate business_profile for favorite {favorite.id}: {e}")
            favorite.delete()
            deleted_count += 1
    
    print(f"Migration completed: {updated_count} favorites updated, {deleted_count} orphaned favorites deleted")


def reverse_populate_business_profile(apps, schema_editor):
    """
    Reverse migration - set business_profile to None (field will be removed)
    """
    # Nothing to do here as the field will be removed
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0044_populate_template_structure"),
    ]

    operations = [
        # Step 1: Add business_profile field as nullable
        migrations.AddField(
            model_name='favorite',
            name='business_profile',
            field=models.ForeignKey(
                null=True,
                blank=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name='favorites',
                to='core.businessprofile'
            ),
        ),
        
        # Step 2: Populate existing records
        migrations.RunPython(
            populate_business_profile_for_existing_favorites,
            reverse_populate_business_profile
        ),
        
        # Step 3: Remove old unique_together constraint
        migrations.AlterUniqueTogether(
            name='favorite',
            unique_together=set(),
        ),
        
        # Step 4: Make business_profile non-nullable
        migrations.AlterField(
            model_name='favorite',
            name='business_profile',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name='favorites',
                to='core.businessprofile'
            ),
        ),
        
        # Step 5: Add new unique_together constraint with business_profile
        migrations.AlterUniqueTogether(
            name='favorite',
            unique_together={('user', 'document', 'business_profile')},
        ),
    ]
