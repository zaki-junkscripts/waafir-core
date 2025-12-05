# Generated manually for populating template_structure in existing prompts

from django.db import migrations


def populate_template_structure(apps, schema_editor):
    """Populate template_structure for existing AI_ORGANIZE prompts that don't have it."""
    AIPromptConfig = apps.get_model('core', 'AIPromptConfig')
    
    default_template = {
        "Corporate Documents": {
            "Certificate of Incorporation": [],
            "Memorandum and Articles of Association": [],
            "Board Resolutions": [],
            "Shareholders' Agreements": [],
            "Cap Table": []
        },
        "Financial Statements": {
            "Audited Accounts": [],
            "Management Accounts": [],
            "Budgets and Forecasts": [],
            "Tax Filings": []
        },
        "Legal Documents": {
            "Contracts": [],
            "Litigation": [],
            "Regulatory Filings": []
        },
        "Operational Data": {
            "Customer Data": [],
            "Supplier Information": [],
            "Asset Registers": []
        },
        "Business Overview & Presentations": {
            "Pitch Decks": [],
            "Business Plans": [],
            "Investor Presentations": []
        }
    }
    
    # Update all AI_ORGANIZE prompts that don't have template_structure
    prompts_to_update = AIPromptConfig.objects.filter(
        feature='ai_organize'
    )
    
    updated = 0
    for prompt in prompts_to_update:
        if not prompt.template_structure:
            prompt.template_structure = default_template
            prompt.save(update_fields=['template_structure'])
            updated += 1
    
    if updated > 0:
        print(f"Updated {updated} AI Organize prompts with default template structure")


def reverse_populate_template_structure(apps, schema_editor):
    """Reverse migration - set template_structure to None."""
    AIPromptConfig = apps.get_model('core', 'AIPromptConfig')
    AIPromptConfig.objects.filter(feature='ai_organize').update(template_structure=None)


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0042_add_template_structure_to_prompt_config'),
    ]

    operations = [
        migrations.RunPython(
            populate_template_structure,
            reverse_populate_template_structure
        ),
    ]

