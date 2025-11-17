from django.contrib.auth.backends import ModelBackend
from django.contrib.auth import get_user_model
import logging

logger = logging.getLogger(__name__)
User = get_user_model()

class EmailAuthenticationBackend(ModelBackend):
    """
    Custom authentication backend that allows users to authenticate using their email address.
    This handles cases where the username field might not be properly synchronized with email.
    """
    
    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None or password is None:
            return None
            
        try:
            # Try to find user by email first
            user = User.objects.get(email=username)
            
            # Check if the password is correct
            if user.check_password(password):
                # Check if user account is active
                if not user.is_active:
                    logger.warning(f"Authentication failed - user account is inactive: {username}")
                    return None
                return user
            else:
                logger.warning(f"Authentication failed - incorrect password for email: {username}")
                return None
                
        except User.DoesNotExist:
            logger.warning(f"Authentication failed - user does not exist for email: {username}")
            return None
        except Exception as e:
            logger.error(f"Authentication error for email {username}: {str(e)}")
            return None

    def get_user(self, user_id):
        try:
            return User.objects.get(pk=user_id)
        except User.DoesNotExist:
            return None 