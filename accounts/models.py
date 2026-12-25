import re

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.core.validators import MinLengthValidator, RegexValidator
from django.db import models
from django.utils import timezone

MOBILE_PATTERN = re.compile(r"^[6-9]\d{9}$")
mobile_validator = RegexValidator(
    regex=MOBILE_PATTERN.pattern,
    message="Enter a 10-digit mobile number starting with 6, 7, 8, or 9.",
)


class UserManager(BaseUserManager):
    """Creates users for the mobile-number login field."""

    use_in_migrations = True

    def _clean_mobile(self, mobile):
        mobile = (mobile or "").strip()
        if not MOBILE_PATTERN.fullmatch(mobile):
            raise ValueError(
                "Mobile number must be 10 digits and start with 6, 7, 8, or 9."
            )
        return mobile

    def _clean_email(self, email):
        if email is None:
            return None
        email = self.normalize_email(str(email).strip())
        return email or None

    def create_user(self, mobile, password=None, **extra_fields):
        mobile = self._clean_mobile(mobile)
        full_name = (extra_fields.get("full_name") or "").strip()
        if not 2 <= len(full_name) <= 100:
            raise ValueError("Full name must be 2 to 100 characters.")
        extra_fields["full_name"] = full_name
        extra_fields["email"] = self._clean_email(extra_fields.get("email"))
        consent_version = extra_fields.get("consent_version") or ""
        if extra_fields.get("consent_at") is None or not consent_version.strip():
            raise ValueError("Consent time and consent version are required.")
        if len(consent_version.strip()) > 10:
            raise ValueError("Consent version must be 10 characters or fewer.")
        extra_fields["consent_version"] = consent_version.strip()

        user = self.model(mobile=mobile, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, mobile, password=None, **extra_fields):
        extra_fields["role"] = User.Role.ADMIN
        extra_fields["account_status"] = User.AccountStatus.ACTIVE
        extra_fields["is_staff"] = True
        extra_fields["is_superuser"] = True
        extra_fields.setdefault("consent_at", timezone.now())
        extra_fields.setdefault("consent_version", User.CONSENT_VERSION)
        return self.create_user(mobile, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    """A LabourLink account. The person logs in with a mobile number."""

    CONSENT_VERSION = "1.0"

    class Role(models.TextChoices):
        MIGRANT = "MIGRANT", "Migrant"
        CONTRACTOR = "CONTRACTOR", "Contractor"
        OWNER = "OWNER", "Owner"
        ADMIN = "ADMIN", "Admin"

    class AccountStatus(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        SUSPENDED = "SUSPENDED", "Suspended"
        DEACTIVATED = "DEACTIVATED", "Deactivated"

    class VerificationStatus(models.TextChoices):
        UNVERIFIED = "UNVERIFIED", "Unverified"
        PENDING = "PENDING", "Pending"
        VERIFIED = "VERIFIED", "Verified"
        REJECTED = "REJECTED", "Rejected"

    mobile = models.CharField(
        max_length=10,
        unique=True,
        validators=[mobile_validator],
    )
    full_name = models.CharField(max_length=100, validators=[MinLengthValidator(2)])
    email = models.EmailField(max_length=254, unique=True, null=True, blank=True)
    role = models.CharField(max_length=20, choices=Role.choices)
    account_status = models.CharField(
        max_length=20,
        choices=AccountStatus.choices,
        default=AccountStatus.ACTIVE,
    )
    verification_status = models.CharField(
        max_length=20,
        choices=VerificationStatus.choices,
        default=VerificationStatus.UNVERIFIED,
    )
    must_change_password = models.BooleanField(default=False)
    failed_logins = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    consent_at = models.DateTimeField()
    consent_version = models.CharField(max_length=10)
    deletion_requested_at = models.DateTimeField(null=True, blank=True)
    is_staff = models.BooleanField(default=False)

    objects = UserManager()

    USERNAME_FIELD = "mobile"
    REQUIRED_FIELDS = ["full_name"]

    def save(self, *args, **kwargs):
        self.mobile = (self.mobile or "").strip()
        self.full_name = (self.full_name or "").strip()
        self.email = BaseUserManager.normalize_email(self.email) or None
        super().save(*args, **kwargs)

    @property
    def is_active(self):
        """Django allows login only when this is true."""
        return self.account_status == self.AccountStatus.ACTIVE

    def __str__(self):
        return f"{self.full_name} ({self.mobile})"
