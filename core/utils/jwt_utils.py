import jwt
import time
import os
import uuid
from django.conf import settings
import logging

logger = logging.getLogger(__name__)

import jwt
import time
import os
import uuid
import logging

logger = logging.getLogger(__name__)

def generate_onlyoffice_token(document_url, document_key, file_type="xlsx", permissions=None):
    """
    Generate a JWT token for ONLYOFFICE Document Server in embedded view mode
    
    Args:
        document_url (str): URL where the document can be accessed
        document_key (str): Unique identifier for the document
        file_type (str): File extension (default: xlsx)
        permissions (dict): Document permissions
        
    Returns:
        str: JWT token for ONLYOFFICE embedded view
    """
    # Default permissions for view-only mode
    default_permissions = {
        "edit": False,
        "download": False,
        "review": False,
        "print": False,
        "comment": False,
        "copy": False,
        "fillForms": False
    }

    # Merge provided permissions with defaults
    if permissions:
        default_permissions.update(permissions)

    # Build payload for embedded view
    current_time = int(time.time())
    payload = {
        "iss": "Waafir",  # Add issuer
        "sub": str(document_key),  # Add subject
        "document": {
            "fileType": file_type,
            "key": str(document_key),
            "title": f"{document_key}.{file_type}",
            "url": document_url,
            "permissions": default_permissions
        },
        "editorConfig": {
            "mode": "view",
            "lang": "en",
            "customization": {
                "compactToolbar": True,
                "hideRightMenu": True,
                "hideRulers": True,
                "forceSave": False,
                "chat": False,
                "comments": False,
                "zoom": 100,
                "leftMenu": False,
                "rightMenu": False,
                "toolbar": False,
                "header": False,
                "statusBar": False,
                "autosave": False
            }
        },
        "iat": current_time,
        "exp": current_time + 300,  # Token expires in 5 minutes
    }

    # Get JWT secret from environment variable
    jwt_secret = os.environ.get("ONLYOFFICE_JWT_SECRET", "waafir_secret_123")
    
    logger.info(f"Generating JWT token for document {document_key} with URL {document_url}")
    logger.debug(f"JWT Payload: {payload}")
    
    try:
        # Use HS256 algorithm
        token = jwt.encode(payload, jwt_secret, algorithm='HS256')
        
        # Decode bytes to string if necessary
        if isinstance(token, bytes):
            token = token.decode('utf-8')
            
        return token
        
    except Exception as e:
        logger.error(f"Error generating JWT token: {str(e)}")
        return None

def validate_token(token, document_id):
    """
    Validate a JWT token from ONLYOFFICE
    
    Args:
        token (str): JWT token to validate
        document_id (str): ID of the document being accessed
        
    Returns:
        bool: True if token is valid, False otherwise
    """
    try:
        # Get JWT secret from environment variable
        jwt_secret = os.environ.get("ONLYOFFICE_JWT_SECRET", "waafir_secret_123")
        
        # Decode and verify the token
        payload = jwt.decode(token, jwt_secret, algorithms=["HS256"])
        
        # Check if token has expired
        current_time = int(time.time())
        if 'exp' in payload and payload['exp'] < current_time:
            logger.warning(f"JWT token expired for document {document_id}")
            return False
            
        # Check if document key matches
        if 'document' in payload and 'key' in payload['document']:
            return str(payload['document']['key']) == str(document_id)
            
        # Check if token contains file URL with document ID
        if 'document' in payload and 'url' in payload['document']:
            url = payload['document']['url']
            return str(document_id) in url
            
        logger.warning(f"JWT token validation failed for document {document_id}")
        return False
        
    except jwt.InvalidTokenError as e:
        logger.error(f"Invalid JWT token for document {document_id}: {str(e)}")
        return False
    except Exception as e:
        logger.error(f"Error validating JWT token for document {document_id}: {str(e)}")
        return False 