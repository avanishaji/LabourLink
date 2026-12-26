"""Audit log and account control by the administrator."""

from django.db import transaction
from django.utils.crypto import get_random_string

from accounts.models import User

from .models import AdminActivity


class AdminActionError(Exception):
    pass


def client_ip(request):
    return request.META.get("REMOTE_ADDR")


def record_activity(admin, action, target, reason="", ip=None):
    AdminActivity.objects.create(
        admin=admin,
        action=action,
        target_type=type(target).__name__,
        target_id=target.pk,
        reason=reason,
        ip=ip,
    )


def _locked_target(admin, user_id):
    if admin.role != User.Role.ADMIN:
        raise AdminActionError("Only an administrator can do this.")
    user = User.objects.select_for_update().get(pk=user_id)
    if user.role == User.Role.ADMIN:
        raise AdminActionError("Administrator accounts cannot be changed here.")
    return user


# action -> (statuses it is allowed from, new status)
STATUS_ACTIONS = {
    "SUSPEND": ([User.AccountStatus.ACTIVE], User.AccountStatus.SUSPENDED),
    "REACTIVATE": ([User.AccountStatus.SUSPENDED], User.AccountStatus.ACTIVE),
    "DEACTIVATE": (
        [User.AccountStatus.ACTIVE, User.AccountStatus.SUSPENDED],
        User.AccountStatus.DEACTIVATED,
    ),
}


@transaction.atomic
def change_account_status(*, admin, user_id, action, reason, ip=None):
    user = _locked_target(admin, user_id)
    reason = reason.strip()
    if not reason:
        raise AdminActionError("Enter a reason.")
    allowed_from, new_status = STATUS_ACTIONS.get(action, ([], None))
    if user.account_status not in allowed_from:
        raise AdminActionError("This change is not allowed for the current status.")
    user.account_status = new_status
    user.save(update_fields=["account_status"])
    record_activity(admin, action, user, reason=reason, ip=ip)
    return user


@transaction.atomic
def issue_temporary_password(*, admin, user_id, ip=None):
    """Returns the password so it can be shown once. It is not stored."""
    user = _locked_target(admin, user_id)
    if not user.is_active:
        raise AdminActionError("The account is not active.")
    password = get_random_string(12, "abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ23456789")
    user.set_password(password)
    user.must_change_password = True
    user.failed_logins = 0
    user.locked_until = None
    user.save(update_fields=["password", "must_change_password", "failed_logins", "locked_until"])
    record_activity(admin, "TEMPORARY_PASSWORD", user, ip=ip)
    return password
