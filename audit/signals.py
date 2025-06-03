from django.db.models.signals import post_save
from django.dispatch import receiver
from auditlog.models import LogEntry
from .models import LogEntryMaskedEmail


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


@receiver(post_save, sender=LogEntry)
def create_masked_email(sender, instance, created, **kwargs):
    """
    Create or update the masked email when a LogEntry is saved.
    """
    if instance.actor:
        masked_email = mask_email(instance.actor.email) if hasattr(instance.actor, 'email') else None
        user_name = get_user_full_name(instance.actor)
        
        LogEntryMaskedEmail.objects.update_or_create(
            log_entry=instance,
            defaults={
                'masked_email': masked_email,
                'user_name': user_name
            }
        ) 