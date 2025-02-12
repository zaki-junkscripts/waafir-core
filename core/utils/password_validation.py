from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _
import re

class StrictPasswordValidator:
    """
    Validate that the password meets strict security requirements:
    1. At least 8 characters long
    2. Contains at least one uppercase letter
    3. Contains at least one lowercase letter
    4. Contains at least one digit
    5. Contains at least one special character
    6. No more than 2 consecutive identical characters
    """
    
    def __init__(self, min_length=8):
        self.min_length = min_length

    def validate(self, password, user=None):
        if len(password) < self.min_length:
            raise ValidationError(
                _("Password must be at least %(min_length)d characters long."),
                code='password_too_short',
                params={'min_length': self.min_length},
            )
            
        if not re.search(r'[A-Z]', password):
            raise ValidationError(
                _("Password must contain at least one uppercase letter."),
                code='password_no_upper',
            )
            
        if not re.search(r'[a-z]', password):
            raise ValidationError(
                _("Password must contain at least one lowercase letter."),
                code='password_no_lower',
            )
            
        if not re.search(r'\d', password):
            raise ValidationError(
                _("Password must contain at least one digit."),
                code='password_no_digit',
            )
            
        if not re.search(r'[!@#$%^&*(),.?":{}|<>]', password):
            raise ValidationError(
                _("Password must contain at least one special character (!@#$%^&*(),.?\":{}|<>)."),
                code='password_no_special',
            )
            
        # Check for consecutive identical characters
        if re.search(r'(.)\1{2,}', password):
            raise ValidationError(
                _("Password cannot contain more than two consecutive identical characters."),
                code='password_consecutive_chars',
            )

    def get_help_text(self):
        return _(
            "Your password must contain at least %(min_length)d characters, "
            "including uppercase and lowercase letters, numbers, and special characters. "
            "It cannot contain more than two consecutive identical characters."
        ) % {'min_length': self.min_length} 