from django.db.models.signals import post_save
from django.dispatch import receiver
from auditlog.models import LogEntry
from .models import LogEntryMaskedEmail
from core.models import UserBusinessProfile, Document
from core.middleware.organization_context import get_current_organization_id
from django.contrib.contenttypes.models import ContentType
import json


def mask_email(email):
    """
    Mask an email address by showing first 5 chars and last part of username.
    Example: abubakerhabib@gmail.com becomes abuba****habib@gmail.com
    """
    if not email:
        return None
        
    try:
        username, domain = email.split('@')
        username_length = len(username)
        
        if username_length <= 8:  # If username is too short, just show as is
            return email
            
        # Show first 5 characters and last part after the asterisks
        visible_start = 5  # Number of characters to show at start
        visible_end = 5    # Number of characters to show at end
        
        if username_length <= (visible_start + visible_end):
            return email
            
        masked_length = username_length - visible_start - visible_end
        masked_username = f"{username[:visible_start]}{'*' * masked_length}{username[-visible_end:]}"
        return f"{masked_username}@{domain}"
    except ValueError:
        return None


def get_user_full_name(user):
    """
    Get the user's full name, falling back to email if name is not set
    """
    if not user:
        return None
        
    if hasattr(user, 'get_full_name'):
        full_name = user.get_full_name().strip()
        if full_name:
            return full_name
            
    if hasattr(user, 'first_name') and hasattr(user, 'last_name'):
        full_name = f"{user.first_name} {user.last_name}".strip()
        if full_name:
            return full_name
            
    return user.email if hasattr(user, 'email') else None


def get_user_organization_id(user):
    """
    Get the user's organization ID from their active business profile
    """
    # First try to get the current organization from thread local storage
    current_org_id = get_current_organization_id()
    if current_org_id:
        return current_org_id
        
    # Fallback to getting the user's first organization
    if not user:
        return None
        
    try:
        # Get the user's active business profile
        user_profile = UserBusinessProfile.objects.filter(user=user).first()
        if user_profile and user_profile.business_profile:
            return user_profile.business_profile.id
    except Exception:
        pass
    return None

@receiver(post_save, sender=LogEntry)
def create_masked_email(sender, instance, created, **kwargs):
    """
    Create or update the masked email when a LogEntry is saved.
    """
    if instance.actor:
        masked_email = mask_email(instance.actor.email) if hasattr(instance.actor, 'email') else None
        user_name = get_user_full_name(instance.actor)
        organization_id = get_user_organization_id(instance.actor)
        
        LogEntryMaskedEmail.objects.update_or_create(
            log_entry=instance,
            defaults={
                'masked_email': masked_email,
                'user_name': user_name,
                'organization_id': organization_id
            }
        )

@receiver(post_save, sender=LogEntry)
def filter_document_actions(sender, instance, created, **kwargs):
    """
    Filter out create actions and update actions (except archiving) for Document model
    """
    if instance.content_type == ContentType.objects.get_for_model(Document):
        if instance.action == 0:  # Create action
            instance.delete()
        elif instance.action == 1:  # Update action
            try:
                changes = instance.changes
                if isinstance(changes, str):
                    changes = json.loads(changes)
                    if 'archived' in changes or 'latest_version' in changes or 'updated_at' in changes:
                        instance.delete()
            except Exception as e:
                print(f"Error processing document changes: {e}")
                # If there's an error parsing changes, keep the log to be safe
                pass 