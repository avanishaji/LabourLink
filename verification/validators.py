"""Checks an uploaded document: size, extension and real content."""

from pathlib import Path

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

MAX_BYTES = 2 * 1024 * 1024
TYPES = {
    ".pdf": ("application/pdf", b"%PDF-"),
    ".jpg": ("image/jpeg", b"\xff\xd8\xff"),
    ".jpeg": ("image/jpeg", b"\xff\xd8\xff"),
    ".png": ("image/png", b"\x89PNG\r\n\x1a\n"),
}


def check_document(upload):
    """Return the file's real type, or raise ValidationError."""
    extension = Path(upload.name).suffix.lower()
    if extension not in TYPES:
        raise ValidationError(_("Upload a PDF, JPG or PNG file."))
    if upload.size == 0:
        raise ValidationError(_("The file is empty."))
    if upload.size > MAX_BYTES:
        raise ValidationError(_("The file must be 2 MB or smaller."))

    mime, signature = TYPES[extension]
    upload.seek(0)
    start = upload.read(len(signature))
    upload.seek(0)
    if start != signature:
        raise ValidationError(_("The file content does not match its type."))
    return mime
