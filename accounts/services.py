"""Business rules for accounts. Views call these; rules do not live in HTML."""

from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import User

PUBLIC_ROLES = (User.Role.MIGRANT, User.Role.CONTRACTOR, User.Role.OWNER)


class RegistrationError(Exception):
    pass


def register_user(*, role, full_name, mobile, password, email=None):
    """Create a public account: active, but not yet verified."""
    if role not in PUBLIC_ROLES:
        raise RegistrationError("This role cannot be registered on the website.")
    try:
        with transaction.atomic():
            return User.objects.create_user(
                mobile=mobile,
                password=password,
                full_name=full_name,
                email=email,
                role=role,
                consent_at=timezone.now(),
                consent_version=User.CONSENT_VERSION,
            )
    except IntegrityError as error:
        raise RegistrationError(
            "An account with this mobile number or email already exists."
        ) from error
