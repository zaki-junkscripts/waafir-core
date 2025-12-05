from django.core.exceptions import ValidationError
from django.core.validators import EmailValidator
from django.conf import settings
import re

import re

def validate_file_size(value):
    """
    Validates that the file size is not greater than the configured maximum
    Args:
        value: The file field value to validate
    Raises:
        ValidationError: If the file size exceeds the maximum
    """
    filesize = value.size
    max_file_size = getattr(settings, 'MAX_FILE_SIZE_BYTES', 30 * 1024 * 1024)  # Default 30MB
    max_file_size_mb = getattr(settings, 'MAX_FILE_SIZE_MB', 30)
    
    if filesize > max_file_size:
        raise ValidationError(f"The maximum file size that can be uploaded is {max_file_size_mb}MB") 


def validate_email_address(email):
    """
    Validates an email address using Django's EmailValidator.
    Args:
        email: The email string to validate
    Raises:
        ValidationError: If the email is not valid
    """
    validator = EmailValidator()
    validator(email)


def validate_and_sanitize_search_query(query):
    """
    Validate and sanitize search query input to prevent DoS and injection attacks.
    
    Args:
        query: Raw search query string
        
    Returns:
        tuple: (sanitized_query, error_message)
               If error_message is not None, the query is invalid
    """
    if not query:
        return None, 'Search query is required'
    
    # Get max length from settings, default to 200
    max_length = getattr(settings, 'SEARCH_QUERY_MAX_LENGTH', 200)
    
    # Check length
    if len(query) > max_length:
        return None, f'Search query must not exceed {max_length} characters'
    
    # Strip whitespace
    query = query.strip()
    
    if not query:
        return None, 'Search query cannot be empty'
    
    # Remove control characters (except newline, tab, carriage return)
    # This prevents injection of control sequences
    query = re.sub(r'[\x00-\x08\x0B-\x0C\x0E-\x1F\x7F]', '', query)
    
    # Remove potentially dangerous characters for injection prevention
    # Remove SQL injection attempt patterns (semicolons, comment markers, etc.)
    # Note: Django ORM with icontains is parameterized and safe, but we're being defensive
    dangerous_patterns = [
        r'[;]',  # Semicolons (SQL statement separators)
        r'--',   # SQL comments
        r'/\*',  # SQL block comments start
        r'\*/',  # SQL block comments end
        r'`',    # Backticks (MySQL identifier quotes)
        r'\[',   # SQL Server identifier brackets
        r'\]',   # SQL Server identifier brackets
        r'xp_',  # SQL Server extended procedures (case-insensitive)
        r'sp_',  # SQL Server stored procedures (case-insensitive)
        r'exec\s*\(',  # SQL exec() function calls
        r'union\s+select',  # SQL UNION SELECT injection
        r'drop\s+',  # SQL DROP statements
        r'delete\s+from',  # SQL DELETE statements
        r'insert\s+into',  # SQL INSERT statements
        r'update\s+.*\s+set',  # SQL UPDATE statements
    ]
    
    for pattern in dangerous_patterns:
        query = re.sub(pattern, '', query, flags=re.IGNORECASE)
    
    # Remove null bytes (already handled by control character removal, but being explicit)
    query = query.replace('\x00', '')
    
    # Normalize whitespace (replace multiple spaces/tabs with single space)
    query = re.sub(r'\s+', ' ', query)
    
    # Remove leading/trailing whitespace again after normalization
    query = query.strip()
    
    if not query:
        return None, 'Search query cannot be empty after sanitization'
    
    return query, None


def validate_text_field(value, field_name='Field', field_type='general'):
    """
    Validates that a text field contains only allowed characters.
    Uses an allowlist approach - only allows valid characters and blocks everything else.
    
    Args:
        value: The text value to validate
        field_name: The name of the field for error message (optional)
        field_type: Type of field ('name', 'company_name', 'address', 'registration_number', 'general')
                   Determines which characters are allowed
    Raises:
        ValidationError: If invalid characters are found
    """
    if not value:
        return
    
    # Define allowed characters based on field type
    allowed_patterns = {
        'name': r'^[a-zA-Z\s\-\'\.]+$',  # Letters, spaces, hyphens, apostrophes, periods (for titles)
        'company_name': r'^[a-zA-Z0-9\s\-\'\.\,\&]+$',  # Letters, numbers, spaces, hyphens, apostrophes, periods, commas, ampersands
        'address': r'^[a-zA-Z0-9\s\-\'\.\,\/\#]+$',  # Letters, numbers, spaces, hyphens, apostrophes, periods, commas, slashes, hash
        'registration_number': r'^[a-zA-Z0-9\s\-]+$',  # Letters, numbers, spaces, hyphens
        'general': r'^[a-zA-Z0-9\s\-\'\.\,]+$'  # Default: Letters, numbers, spaces, hyphens, apostrophes, periods, commas
    }
    
    # Get the pattern for the field type, default to 'general'
    pattern = allowed_patterns.get(field_type, allowed_patterns['general'])
    
    # Check if value matches the allowed pattern
    if not re.match(pattern, value):
        # Find invalid characters to show in error message
        # Extract the character class from the pattern (remove anchors and quantifiers)
        char_class_pattern = pattern.replace('^', '').replace('$', '').replace('+', '')
        
        invalid_chars = []
        for char in value:
            # Check if character matches the allowed character class
            if not re.match(char_class_pattern, char):
                if char not in invalid_chars:
                    invalid_chars.append(char)
                    if len(invalid_chars) >= 3:  # Limit to 3 examples
                        break
        
        if invalid_chars:
            invalid_examples = ', '.join(f"'{c}'" for c in invalid_chars[:3])
            raise ValidationError(
                f'{field_name} contains invalid characters ({invalid_examples}). '
                f'Only letters, numbers, and common punctuation are allowed.'
            )
        else:
            # Fallback error if we couldn't identify specific invalid characters
            raise ValidationError(
                f'{field_name} contains invalid characters. '
                f'Only letters, numbers, and common punctuation are allowed.'
            )