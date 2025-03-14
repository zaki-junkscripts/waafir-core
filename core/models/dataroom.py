import uuid
from django.db import models
from .base_model import BaseModel
from .business_profile import BusinessProfile


class Dataroom(BaseModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255)
    business_profile = models.OneToOneField(
        BusinessProfile, 
        on_delete=models.CASCADE,
        related_name='dataroom'
    )
    
    # Security configurations
    enable_secure_overlay = models.BooleanField(default=True, help_text="Enable secure overlay when switching windows/tabs")
    disable_right_click = models.BooleanField(default=True, help_text="Disable right-click context menu")
    disable_left_click = models.BooleanField(default=True, help_text="Disable left-click interactions")

    class Meta:
        db_table = 'datarooms'

    def __str__(self):
        return self.name 