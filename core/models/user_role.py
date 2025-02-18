import uuid
from django.db import models
from .base_model import BaseModel
from .custom_user import CustomUser


class UserRole(BaseModel):
    class UserRoles(models.TextChoices):
        SUPER_ADMIN = 'superadmin', 'Super Admin'
        ADMIN = 'admin', 'Admin'
        STAFF = 'staff', 'Staff'
        USER = 'user', 'User'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='user_roles')
    role = models.CharField(
        max_length=20,
        choices=UserRoles.choices,
        default=UserRoles.USER
    )

    class Meta:
        db_table = 'user_roles'
        unique_together = ('user', 'role')

    def __str__(self):
        return f"{self.user} - {self.role}" 