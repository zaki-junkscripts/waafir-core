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

    class Meta:
        db_table = 'datarooms'

    def __str__(self):
        return self.name 