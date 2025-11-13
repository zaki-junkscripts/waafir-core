from django.db import models
from django.utils import timezone
from datetime import timedelta
import random
from .custom_user import CustomUser
from django.conf import settings
from cryptography.fernet import Fernet
import logging

class OTPCode(models.Model):
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='otp_codes')
    code = models.CharField(max_length=255)  # Stores encrypted code
    created_at = models.DateTimeField(auto_now_add=True)
    is_used = models.BooleanField(default=False)
    
    def __init__(self, *args, **kwargs):
        self._plain_code = None  # Temporary storage for plain code
        super().__init__(*args, **kwargs)

    @property
    def plain_code(self):
        return self._plain_code

    @classmethod
    def generate_otp(cls, user):
        try:
            # Invalidate all previous unused codes
            cls.objects.filter(user=user, is_used=False).update(is_used=True)
            
            # Check if we're in dev mode - use '0000' as the code
            env = getattr(settings, 'ENV', '').lower()
            if env == 'dev':
                plain_code = '000000'
            else:
                # Generate new 6-digit code
                plain_code = ''.join([str(random.randint(0, 9)) for _ in range(6)])
            
            # Encrypt the code
            cipher_suite = Fernet(settings.ENCRYPTION_KEY.encode())
            encrypted_code = cipher_suite.encrypt(plain_code.encode())
            encrypted_string = encrypted_code.decode('utf-8')
            
            # Create new OTP instance
            otp = cls.objects.create(user=user, code=encrypted_string)
            otp._plain_code = plain_code  # Store plain code temporarily
            
            return otp
        except Exception as e:
            logger = logging.getLogger(__name__)
            logger.error(f"Error generating OTP: {str(e)}")
            raise

    def is_valid(self):
        # Check if code is not used and not expired (valid for 10 minutes)
        return (not self.is_used and 
                self.created_at >= timezone.now() - timedelta(minutes=10))
    
    def verify_code(self, input_code):
        # Check if we're in dev mode - always accept '000000'
        env = getattr(settings, 'ENV', '').lower()
        if env == 'dev' and input_code == '000000':
            return True
        
        if not self.is_valid():
            return False
            
        try:
            # Decrypt stored code and compare with input
            cipher_suite = Fernet(settings.ENCRYPTION_KEY.encode())
            decrypted_stored = cipher_suite.decrypt(self.code.encode('utf-8')).decode('utf-8')
            return decrypted_stored == input_code
        except Exception as e:
            logger = logging.getLogger(__name__)
            logger.error(f"Error verifying OTP: {str(e)}")
            return False

    class Meta:
        ordering = ['-created_at'] 