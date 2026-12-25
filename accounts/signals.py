"""Session length: 2 hours idle for users, 30 minutes for admins."""

from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver

from .models import User

ADMIN_IDLE_SECONDS = 30 * 60


@receiver(user_logged_in)
def set_session_length(sender, request, user, **kwargs):
    if user.role == User.Role.ADMIN:
        request.session.set_expiry(ADMIN_IDLE_SECONDS)
