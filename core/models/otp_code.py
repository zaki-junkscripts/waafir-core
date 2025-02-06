from django.db import models
from django.utils import timezone
from datetime import timedelta
import random
from .custom_user import CustomUser

class OTPCode(models.Model):
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='otp_codes')
    code = models.CharField(max_length=6)
    created_at = models.DateTimeField(auto_now_add=True)
    is_used = models.BooleanField(default=False)

    @classmethod
    def generate_otp(cls, user):
        # Invalidate all previous unused codes
        cls.objects.filter(user=user, is_used=False).update(is_used=True)
        
        # Generate new 6-digit code
        code = ''.join([str(random.randint(0, 9)) for _ in range(6)])
        return cls.objects.create(user=user, code=code)

    def is_valid(self):
        # Check if code is not used and not expired (valid for 10 minutes)
        return (not self.is_used and 
                self.created_at >= timezone.now() - timedelta(minutes=10))

    class Meta:
        ordering = ['-created_at'] 