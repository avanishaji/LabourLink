"""Vacancy rules."""

from django.db import transaction
from django.utils import timezone

from accounts.models import User
from projects.models import ContractorApplication, Project, ProjectRequirement

from .models import JobVacancy
from .seats import committed_seats, held_seats

Status = JobVacancy.Status
FIELDS = (
    "title", "description", "openings", "wage_amount", "wage_period", "hours_per_day",
    "conditions", "accommodation", "food", "start_date", "end_date", "apply_by",
)


class JobError(Exception):
    pass


def _require_verified_contractor(user):
    if user.role != User.Role.CONTRACTOR or not user.is_active:
        raise JobError("Your account cannot do this.")
    if user.verification_status != User.VerificationStatus.VERIFIED:
        raise JobError("Your account must be verified first.")


def _lock_awarded_project(user, project_id):
    """Lock the project and check that this contractor currently holds it."""
    project = Project.objects.select_for_update().get(pk=project_id)
    application = project.awarded_application
    if (
        project.status != Project.Status.AWARDED
        or application is None
        or application.status != ContractorApplication.Status.SELECTED
        or application.contractor.user_id != user.pk
    ):
        raise JobError("You can do this only on a project awarded to you.")
    if not project.owner.user.is_active:
        raise JobError("The project owner's account is not active.")
    return project


def own_vacancies(user):
    """Vacancies this contractor created, including on projects they later lost."""
    return JobVacancy.objects.filter(contractor_application__contractor__user=user)


def _check(vacancy, project, *, apply_by_changed):
    if vacancy.end_date < vacancy.start_date:
        raise JobError("The end date must be on or after the start date.")
    if vacancy.start_date < project.start_date or vacancy.end_date > project.end_date:
        raise JobError("The job dates must be within the project dates.")
    if vacancy.apply_by > vacancy.start_date:
        raise JobError("The last date to apply must be on or before the start date.")
    if apply_by_changed and vacancy.apply_by < timezone.localdate():
        raise JobError("The last date to apply cannot be in the past.")
    if vacancy.openings < 1:
        raise JobError("Enter at least 1 opening.")
    if vacancy.openings < held_seats(vacancy):
        raise JobError("Openings cannot be fewer than the seats already held.")

    requirement = vacancy.requirement
    free = requirement.workers_required - committed_seats(requirement, excluding=vacancy.pk)
    if vacancy.openings > free:
        raise JobError(f"Only {max(free, 0)} opening(s) are available for {requirement.skill}.")


@transaction.atomic
def create_vacancy(*, user, requirement_id, data):
    _require_verified_contractor(user)
    requirement = ProjectRequirement.objects.select_related("skill").get(pk=requirement_id)
    project = _lock_awarded_project(user, requirement.project_id)
    requirement.refresh_from_db()
    vacancy = JobVacancy(
        requirement=requirement,
        contractor_application=project.awarded_application,
        **{name: data[name] for name in FIELDS},
    )
    _check(vacancy, project, apply_by_changed=True)
    vacancy.save()
    return vacancy


def _lock_own(user, vacancy_id):
    """Lock in the fixed order: project first, then vacancy."""
    project_id = (
        own_vacancies(user).filter(pk=vacancy_id)
        .values_list("requirement__project_id", flat=True).first()
    )
    if project_id is None:
        raise JobError("Vacancy not found.")
    project = _lock_awarded_project(user, project_id)
    vacancy = own_vacancies(user).select_for_update().get(pk=vacancy_id)
    if vacancy.contractor_application_id != project.awarded_application_id:
        raise JobError("This vacancy can no longer be changed.")
    return project, vacancy


@transaction.atomic
def update_vacancy(*, user, vacancy_id, data):
    _require_verified_contractor(user)
    project, vacancy = _lock_own(user, vacancy_id)
    if vacancy.status != Status.OPEN:
        raise JobError("Only an open vacancy can be edited.")
    old_apply_by = vacancy.apply_by
    for name in FIELDS:
        setattr(vacancy, name, data[name])
    _check(vacancy, project, apply_by_changed=vacancy.apply_by != old_apply_by)
    vacancy.save()
    return vacancy


@transaction.atomic
def close_vacancy(*, user, vacancy_id):
    _require_verified_contractor(user)
    _, vacancy = _lock_own(user, vacancy_id)
    if vacancy.status != Status.OPEN:
        raise JobError("Only an open vacancy can be closed.")
    vacancy.status = Status.CLOSED
    vacancy.save()
    return vacancy


@transaction.atomic
def cancel_vacancy(*, user, vacancy_id):
    _require_verified_contractor(user)
    _, vacancy = _lock_own(user, vacancy_id)
    if vacancy.status == Status.CANCELLED:
        raise JobError("This vacancy is already cancelled.")
    vacancy.status = Status.CANCELLED
    vacancy.save()
    return vacancy


def project_vacancies(project):
    return JobVacancy.objects.filter(requirement__project=project)


def close_project_vacancies(project):
    """Called when a project is completed."""
    project_vacancies(project).filter(status=Status.OPEN).update(
        status=Status.CLOSED, updated_at=timezone.now()
    )


def cancel_project_vacancies(project):
    """Called when a project is cancelled or its contractor is removed."""
    project_vacancies(project).exclude(status=Status.CANCELLED).update(
        status=Status.CANCELLED, updated_at=timezone.now()
    )


def available_vacancies():
    """Vacancies a worker may see (BR-05, BR-17)."""
    active = User.AccountStatus.ACTIVE
    return JobVacancy.objects.filter(
        status=Status.OPEN,
        apply_by__gte=timezone.localdate(),
        requirement__project__status=Project.Status.AWARDED,
        requirement__project__owner__user__account_status=active,
        contractor_application__contractor__user__account_status=active,
    )
