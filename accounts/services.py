"""Business rules for accounts. Views call these; rules do not live in HTML."""

from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import (
    ContractorProfile,
    MigrantPreferredDistrict,
    MigrantProfile,
    OwnerProfile,
    User,
)

PUBLIC_ROLES = (User.Role.MIGRANT, User.Role.CONTRACTOR, User.Role.OWNER)


class RegistrationError(Exception):
    pass


def register_user(*, role, full_name, mobile, password, email=None):
    """Create a public account: active, but not yet verified."""
    if role not in PUBLIC_ROLES:
        raise RegistrationError("This role cannot be registered on the website.")
    try:
        with transaction.atomic():
            user = User.objects.create_user(
                mobile=mobile,
                password=password,
                full_name=full_name,
                email=email,
                role=role,
                consent_at=timezone.now(),
                consent_version=User.CONSENT_VERSION,
            )
            get_profile(user)
            return user
    except IntegrityError as error:
        raise RegistrationError(
            "An account with this mobile number or email already exists."
        ) from error


PROFILE_MODELS = {
    User.Role.MIGRANT: MigrantProfile,
    User.Role.CONTRACTOR: ContractorProfile,
    User.Role.OWNER: OwnerProfile,
}


def get_profile(user):
    """The profile for the user's role. Created if missing. Admins have none."""
    model = PROFILE_MODELS.get(user.role)
    if model is None:
        return None
    profile, _ = model.objects.get_or_create(user=user)
    return profile


@transaction.atomic
def save_profile(*, user, profile_form, full_name, email, preferred_districts=None):
    """Save account details and the role profile together."""
    user = User.objects.select_for_update().get(pk=user.pk)
    name_changed = user.full_name != full_name
    birth_changed = "date_of_birth" in profile_form.changed_data

    # BR-31: a verified person who changes name or birth date is checked again.
    if (name_changed or birth_changed) and user.verification_status == (
        User.VerificationStatus.VERIFIED
    ):
        user.verification_status = User.VerificationStatus.PENDING

    user.full_name = full_name
    user.email = email
    user.save(update_fields=["full_name", "email", "verification_status"])
    profile = profile_form.save()

    if preferred_districts is not None:
        profile.preferred_districts.all().delete()
        MigrantPreferredDistrict.objects.bulk_create(
            MigrantPreferredDistrict(migrant=profile, district=district)
            for district in preferred_districts
        )
    return user


def missing_for_job_application(profile):
    """What a migrant still has to fill in before applying for a job."""
    missing = []
    if not profile.date_of_birth:
        missing.append("date of birth")
    if not profile.home_state:
        missing.append("home state")
    if not profile.current_district:
        missing.append("current district")
    if not profile.skills.exists():
        missing.append("at least one skill")
    return missing
