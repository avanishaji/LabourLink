"""Login check with lockout. Used by the website login and by /admin/."""

from datetime import timedelta

from django.contrib.auth.backends import ModelBackend
from django.db import transaction
from django.utils import timezone

from .models import User

MAX_FAILED_LOGINS = 5
LOCK_MINUTES = 15


class LockoutBackend(ModelBackend):
    """Locks an account for 15 minutes after 5 wrong passwords in a row."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        mobile = username or kwargs.get("mobile")
        if not mobile or password is None:
            return None

        with transaction.atomic():
            # Lock the row so two attempts at once are both counted.
            user = User.objects.select_for_update().filter(mobile=mobile).first()
            if user is None:
                # Hash anyway, so an unknown number takes about as long.
                User().set_password(password)
                return None

            now = timezone.now()
            if user.locked_until and user.locked_until > now:
                return None

            if not user.check_password(password):
                user.failed_logins += 1
                if user.failed_logins >= MAX_FAILED_LOGINS:
                    user.locked_until = now + timedelta(minutes=LOCK_MINUTES)
                    user.failed_logins = 0
                user.save(update_fields=["failed_logins", "locked_until"])
                return None

            if user.failed_logins or user.locked_until:
                user.failed_logins = 0
                user.locked_until = None
                user.save(update_fields=["failed_logins", "locked_until"])

        # False for suspended and deactivated accounts.
        return user if self.user_can_authenticate(user) else None
