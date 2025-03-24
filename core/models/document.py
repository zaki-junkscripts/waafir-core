import uuid
from django.db import models
from .base_model import BaseModel
from .custom_user import CustomUser
from .dataroom import Dataroom
from core.utils.document_utils import get_document_icon_class


class Document(BaseModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    dataroom = models.ForeignKey(
        Dataroom,
        on_delete=models.CASCADE,
        related_name='documents'
    )
    parent = models.ForeignKey(
        'self',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='children'
    )
    owner = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='owned_documents'
    )
    document_name = models.CharField(max_length=255)
    is_folder = models.BooleanField(default=False)
    latest_version = models.ForeignKey(
        'core.DocumentVersion',  # Use string reference to avoid circular import
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='+'
    )
    document_path = models.CharField(max_length=1024)
    document_type = models.CharField(max_length=50)
    size = models.BigIntegerField(null=True, blank=True)
    restricted_access = models.BooleanField(default=False)
    encrypted = models.BooleanField(default=False)
    watermark_enabled = models.BooleanField(default=False)
    archived = models.BooleanField(default=False)  # New field to indicate if document is archived

    class Meta:
        db_table = 'documents'

    def __str__(self):
        return self.document_name

    @property
    def current_version(self):
        """Returns the current version number of the document"""
        return self.latest_version.version_number if self.latest_version else 0

    @property
    def version_count(self):
        """Returns the total number of versions for this document"""
        return self.versions.count()

    @property
    def latest_unarchived_version(self):
        """Returns the latest non-archived version of the document"""
        return self.versions.filter(archived=False).order_by('-version_number').first()

    @property
    def full_path(self):
        """Dynamically generate the full path based on parent hierarchy"""
        if not self.parent:
            return f"/{self.document_name}" if self.document_name != '/' else '/'
        
        parent_path = self.parent.full_path.rstrip('/')
        return f"{parent_path}/{self.document_name}"

    def save(self, *args, **kwargs):
        # Update document_path based on parent hierarchy
        self.document_path = self.full_path
        # No need to check document_file as it's handled through DocumentVersion
        is_new = self.pk is None  # Check if this is a new document
        super().save(*args, **kwargs)
        
        # If this is a new document, grant owner access permissions
        if is_new:
            from .document_access import DocumentAccess
            DocumentAccess.grant_owner_access(self)

    @property
    def icon_class(self):
        """Returns the appropriate Bootstrap icon class based on document type"""
        return get_document_icon_class(
            is_folder=self.is_folder,
            document_type=self.document_type,
            document_name=self.document_name
        )
