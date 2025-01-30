from django.db import models
from django.contrib.auth.models import AbstractUser


class CustomUser(AbstractUser):

    class UserRoles(models.TextChoices):
        SUPER_ADMIN = 'superAdmin', 'Super Admin'
        ADMIN = 'admin', 'Admin'

    two_factor_enabled = models.BooleanField(default=False)
    nda_signed = models.BooleanField(default=False)
    is_onboarding_completed = models.BooleanField(default=False)
    role = models.CharField(
        max_length=20,
        choices=UserRoles.choices,
        default=UserRoles.ADMIN  # Default role is Admin
    )

    # Remove groups and user_permissions fields
    groups = None
    user_permissions = None
    
    def __str__(self):
        return f"{self.firstname} {self.lastname if self.lastname else ''}"

