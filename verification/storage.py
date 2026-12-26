"""Private folder for identity documents. It has no public web address."""

from django.conf import settings
from django.core.files.storage import FileSystemStorage


class PrivateStorage(FileSystemStorage):
    @property
    def base_location(self):
        return str(settings.PRIVATE_DOCUMENT_ROOT)

    @property
    def location(self):
        return str(settings.PRIVATE_DOCUMENT_ROOT)

    def url(self, name):
        raise ValueError("Identity documents have no public address.")
