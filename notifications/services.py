from django.utils.text import Truncator

from .models import Notification


def notify(user, kind, message, link=""):
    """The one way every module sends an in-app notice."""
    return Notification.objects.create(
        recipient=user, type=kind, message=Truncator(message).chars(255), link=link
    )
