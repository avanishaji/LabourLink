import uuid
from pathlib import Path

from django.conf import settings
from django.db import models

from .storage import PrivateStorage


def random_name(instance, filename):
    """Never keep the uploaded name on disk."""
    return f"{uuid.uuid4().hex}{Path(filename).suffix.lower()}"


class IdentificationDocument(models.Model):
    class DocType(models.TextChoices):
        VOTER_ID = "VOTER_ID", "Voter ID"
        DRIVING_LICENCE = "DRIVING_LICENCE", "Driving licence"
        PASSPORT = "PASSPORT", "Passport"
        OTHER_GOVT_ID = "OTHER_GOVT_ID", "Other government ID"
        BUSINESS_PROOF = "BUSINESS_PROOF", "Business proof"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="documents"
    )
    doc_type = models.CharField(max_length=20, choices=DocType.choices)
    file = models.FileField(upload_to=random_name, storage=PrivateStorage(), blank=True)
    original_name = models.CharField(max_length=255)
    mime = models.CharField(max_length=50)
    size = models.PositiveIntegerField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    is_current = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def is_personal_id(self):
        return self.doc_type != self.DocType.BUSINESS_PROOF
