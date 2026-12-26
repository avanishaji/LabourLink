"""Project rules. Every change of status happens here, inside one transaction."""

from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from accounts.services import get_profile
from dashboard.services import record_activity
from jobs.seats import committed_seats
from jobs.services import (
    cancel_project_vacancies,
    close_project_vacancies,
    project_vacancies,
)
from notifications.services import notify

from .models import ContractorApplication as Application
from .models import Project, ProjectRequirement

Status = Project.Status
AppStatus = Application.Status


class ProjectError(Exception):
    pass


# ---------------------------------------------------------------- helpers
def _require_verified(user, role):
    if user.role != role or not user.is_active:
        raise ProjectError("Your account cannot do this.")
    if user.verification_status != User.VerificationStatus.VERIFIED:
        raise ProjectError("Your account must be verified first.")


def _own_project(user, project_id):
    """Lock the project. Only its owner gets it."""
    try:
        return Project.objects.select_for_update().get(pk=project_id, owner__user=user)
    except Project.DoesNotExist:
        raise ProjectError("Project not found.")


def _notify(user, kind, message, project):
    notify(user, kind, message, link=reverse("projects:detail", args=[project.pk]))


def has_vacancies(project):
    """Once a vacancy exists, the district and dates are locked."""
    return project_vacancies(project).exists()


def edit_mode(project):
    """BR-22: what the owner may change.

    'all'     everything
    'limited' description and address only
    'awarded' description, address, more or changed worker numbers, dates, district
    'none'    nothing
    """
    if project.pk is None or project.status == Status.DRAFT:
        return "all"
    if project.status == Status.OPEN:
        return "limited" if project.applications.exists() else "all"
    if project.status == Status.AWARDED:
        return "awarded"
    return "none"


def editable_fields(project):
    mode = edit_mode(project)
    everything = {"name", "description", "district", "address", "start_date", "end_date"}
    if mode == "all":
        return everything
    if mode == "limited":
        return {"description", "address"}
    if mode == "awarded":
        fields = {"description", "address"}
        if not has_vacancies(project):
            fields |= {"district", "start_date", "end_date"}
        return fields
    return set()


def _check_dates(project, start_changed):
    if project.end_date < project.start_date:
        raise ProjectError("The end date must be on or after the start date.")
    if start_changed and project.start_date < timezone.localdate():
        raise ProjectError("The start date cannot be in the past.")


def _save_requirements(project, rows, mode):
    """rows: list of dicts with skill, workers_required, notes."""
    existing = {r.skill_id: r for r in project.requirements.all()}
    skills = [row["skill"].pk for row in rows]
    if len(skills) != len(set(skills)):
        raise ProjectError("Each skill can be added only once.")

    removed = set(existing) - set(skills)
    if removed and mode != "all":
        raise ProjectError("Skills cannot be removed now.")

    for row in rows:
        requirement = existing.get(row["skill"].pk) or ProjectRequirement(
            project=project, skill=row["skill"]
        )
        number = row["workers_required"]
        lowest = max(1, committed_seats(requirement) if requirement.pk else 0)
        if not lowest <= number <= 1000:
            raise ProjectError(f"{row['skill']}: enter between {lowest} and 1000 workers.")
        requirement.workers_required = number
        requirement.notes = row.get("notes", "")
        requirement.save()
    ProjectRequirement.objects.filter(project=project, skill_id__in=removed).delete()

    if project.status != Status.DRAFT and not project.requirements.exists():
        raise ProjectError("A published project needs at least one skill.")


# ---------------------------------------------------------------- owner actions
@transaction.atomic
def create_project(*, user, data, requirements):
    if user.role != User.Role.OWNER or not user.is_active:
        raise ProjectError("Only owners can create projects.")
    # An unverified owner may save a draft.
    project = Project(owner=get_profile(user), **data)
    _check_dates(project, start_changed=True)
    project.save()
    _save_requirements(project, requirements, "all")
    return project


@transaction.atomic
def update_project(*, user, project_id, data, requirements):
    project = _own_project(user, project_id)
    mode = edit_mode(project)
    if mode == "none":
        raise ProjectError("This project can no longer be changed.")

    allowed = editable_fields(project)
    old_start = project.start_date
    for field in allowed:
        if field in data:
            setattr(project, field, data[field])
    _check_dates(project, start_changed=project.start_date != old_start)
    project.save()
    if mode != "limited" and requirements is not None:
        _save_requirements(project, requirements, mode)
    return project


@transaction.atomic
def publish_project(*, user, project_id):
    _require_verified(user, User.Role.OWNER)
    project = _own_project(user, project_id)
    if project.status != Status.DRAFT:
        raise ProjectError("Only a draft can be published.")
    if not project.requirements.exists():
        raise ProjectError("Add at least one skill requirement first.")
    if project.start_date < timezone.localdate():
        raise ProjectError("Change the start date to today or later first.")
    project.status = Status.OPEN
    project.published_at = timezone.now()
    project.save()
    return project


@transaction.atomic
def cancel_project(*, user, project_id, reason):
    project = _own_project(user, project_id)
    reason = reason.strip()
    if not reason:
        raise ProjectError("Enter a reason.")
    if project.status not in (Status.DRAFT, Status.OPEN, Status.AWARDED):
        raise ProjectError("This project cannot be cancelled.")

    # Awarded: the selected application is terminated; the link stays for history.
    before, after = (
        (AppStatus.SELECTED, AppStatus.TERMINATED)
        if project.status == Status.AWARDED
        else (AppStatus.SUBMITTED, AppStatus.REJECTED)
    )
    affected = list(
        project.applications.filter(status=before).select_related("contractor__user")
    )
    for application in affected:
        application.status = after
        application.decided_at = timezone.now()
        application.save()
        _notify(application.contractor.user, "PROJECT_CANCELLED",
                f"The project '{project.name}' was cancelled", project)
    cancel_project_vacancies(project)
    project.status = Status.CANCELLED
    project.cancel_reason = reason
    project.save()
    return project


@transaction.atomic
def complete_project(*, user, project_id):
    project = _own_project(user, project_id)
    if user.role != User.Role.OWNER or project.status != Status.AWARDED:
        raise ProjectError("Only an awarded project can be completed.")
    close_project_vacancies(project)
    project.status = Status.COMPLETED
    project.save()
    _notify(project.awarded_application.contractor.user, "PROJECT_COMPLETED",
            f"The project '{project.name}' is completed", project)
    return project


@transaction.atomic
def select_contractor(*, user, project_id, application_id):
    _require_verified(user, User.Role.OWNER)
    project = _own_project(user, project_id)
    if project.status != Status.OPEN:
        raise ProjectError("A contractor can be selected only while the project is open.")
    try:
        chosen = project.applications.select_related("contractor__user").get(pk=application_id)
    except Application.DoesNotExist:
        raise ProjectError("Application not found.")
    if chosen.status != AppStatus.SUBMITTED:
        raise ProjectError("This application is no longer waiting for a decision.")
    contractor = chosen.contractor.user
    if not contractor.is_active or contractor.verification_status != "VERIFIED":
        raise ProjectError("This contractor is not eligible at the moment.")

    now = timezone.now()
    chosen.status, chosen.decided_at = AppStatus.SELECTED, now
    chosen.save()
    for other in project.applications.filter(status=AppStatus.SUBMITTED).select_related(
        "contractor__user"
    ):
        other.status, other.decided_at = AppStatus.REJECTED, now
        other.save()
        _notify(other.contractor.user, "NOT_SELECTED",
                f"You were not selected for '{project.name}'", project)
    project.status = Status.AWARDED
    project.awarded_application = chosen
    project.save()
    _notify(contractor, "SELECTED", f"You were selected for '{project.name}'", project)
    return project


# ---------------------------------------------------------------- contractor actions
def open_projects():
    """Open projects of owners whose accounts are active."""
    return Project.objects.filter(
        status=Status.OPEN, owner__user__account_status=User.AccountStatus.ACTIVE
    )


@transaction.atomic
def apply_to_project(*, user, project_id, proposal, workforce_capacity, experience_note=""):
    _require_verified(user, User.Role.CONTRACTOR)
    project = Project.objects.select_for_update().filter(pk=project_id).first()
    if project is None or not open_projects().filter(pk=project.pk).exists():
        raise ProjectError("This project is not open for applications.")
    profile = get_profile(user)
    if project.applications.filter(contractor=profile).exists():
        raise ProjectError("You have already applied to this project.")
    try:
        with transaction.atomic():
            application = Application.objects.create(
                project=project,
                contractor=profile,
                proposal=proposal,
                workforce_capacity=workforce_capacity,
                experience_note=experience_note,
            )
    except IntegrityError:
        raise ProjectError("You have already applied to this project.")
    _notify(project.owner.user, "NEW_APPLICATION",
            f"New contractor application for '{project.name}'", project)
    return application


@transaction.atomic
def withdraw_application(*, user, application_id):
    mine = Application.objects.filter(pk=application_id, contractor__user=user)
    project_id = mine.values_list("project_id", flat=True).first()
    if project_id is None:
        raise ProjectError("Application not found.")
    Project.objects.select_for_update().get(pk=project_id)
    application = mine.get()
    if application.status != AppStatus.SUBMITTED:
        raise ProjectError("Only a submitted application can be withdrawn.")
    application.status, application.decided_at = AppStatus.WITHDRAWN, timezone.now()
    application.save()
    return application


# ---------------------------------------------------------------- admin action
@transaction.atomic
def remove_contractor(*, admin, project_id, reason, ip=None):
    if admin.role != User.Role.ADMIN:
        raise ProjectError("Only an administrator can do this.")
    reason = reason.strip()
    if not reason:
        raise ProjectError("Enter a reason.")
    project = Project.objects.select_for_update().get(pk=project_id)
    if project.status != Status.AWARDED:
        raise ProjectError("This project has no contractor to remove.")
    application = project.awarded_application
    application.status, application.decided_at = AppStatus.TERMINATED, timezone.now()
    application.save()
    cancel_project_vacancies(project)
    project.awarded_application = None
    project.status = Status.OPEN
    project.save()
    record_activity(admin, "REMOVE_CONTRACTOR", project, reason=reason, ip=ip)
    for person in (application.contractor.user, project.owner.user):
        _notify(person, "CONTRACTOR_REMOVED",
                f"The contractor was removed from '{project.name}'", project)
    return project
