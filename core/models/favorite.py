import uuid
from django.db import models
from .base_model import BaseModel
from .custom_user import CustomUser
from .document import Document


class Favorite(BaseModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        CustomUser, 
        on_delete=models.CASCADE,
        related_name='favorites'
    )
    document = models.ForeignKey(
        Document,
        on_delete=models.CASCADE,
        related_name='favorited_by'
    )

    class Meta:
        db_table = 'favorites'
        unique_together = ('user', 'document')

    def __str__(self):
        return f"{self.user} - {self.document}" 