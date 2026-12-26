from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from accounts.models import User
from accounts.services import get_profile
from core.permissions import role_required
from dashboard.services import client_ip
from jobs.seats import committed_seats

from . import services
from .forms import (
    ApplicationForm,
    ProjectFilterForm,
    ProjectForm,
    ReasonForm,
    requirement_formset,
)
from .models import ContractorApplication as Application
from .models import Project

owner_only = role_required(User.Role.OWNER)
contractor_only = role_required(User.Role.CONTRACTOR)
admin_only = role_required(User.Role.ADMIN)


def _run(request, action, success, **kwargs):
    """Call a service and show its result or its refusal."""
    try:
        action(**kwargs)
    except services.ProjectError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, success)


# ------------------------------------------------------------ owner
@never_cache
@owner_only
def my_projects(request):
    projects = Project.objects.filter(owner__user=request.user).annotate(
        waiting=Count("applications", filter=Q(applications__status="SUBMITTED"))
    ).order_by("-created_at", "-pk")
    page = Paginator(projects, 20).get_page(request.GET.get("page"))
    return render(request, "projects/mine.html", {"page": page})


@never_cache
@owner_only
def edit(request, pk=None):
    if pk:
        project = get_object_or_404(Project, pk=pk, owner__user=request.user)
    else:
        project = Project(owner=get_profile(request.user))
    mode = services.edit_mode(project)
    if mode == "none":
        messages.error(request, _("This project can no longer be changed."))
        return redirect("projects:detail", pk=project.pk)

    data = request.POST or None
    form = ProjectForm(data, instance=project, editable=services.editable_fields(project))
    formset = requirement_formset(data, project, mode) if mode != "limited" else None

    if request.method == "POST":
        form_ok = form.is_valid()
        set_ok = formset is None or formset.is_valid()
        if form_ok and set_ok:
            values = {name: form.cleaned_data[name] for name in form.fields}
            rows = formset.rows() if formset is not None else None
            try:
                if pk:
                    services.update_project(
                        user=request.user, project_id=pk, data=values, requirements=rows)
                    saved_pk = pk
                else:
                    saved_pk = services.create_project(
                        user=request.user, data=values, requirements=rows).pk
            except services.ProjectError as error:
                form.add_error(None, str(error))
            else:
                messages.success(request, _("Project saved."))
                return redirect("projects:detail", pk=saved_pk)

    return render(request, "projects/form.html",
                  {"form": form, "formset": formset, "mode": mode, "is_new": pk is None})


@require_POST
@owner_only
def publish(request, pk):
    get_object_or_404(Project, pk=pk, owner__user=request.user)
    _run(request, services.publish_project, _("Project published."),
         user=request.user, project_id=pk)
    return redirect("projects:detail", pk=pk)


@require_POST
@owner_only
def cancel(request, pk):
    get_object_or_404(Project, pk=pk, owner__user=request.user)
    _run(request, services.cancel_project, _("Project cancelled."),
         user=request.user, project_id=pk, reason=request.POST.get("reason", ""))
    return redirect("projects:detail", pk=pk)


@require_POST
@owner_only
def complete(request, pk):
    get_object_or_404(Project, pk=pk, owner__user=request.user)
    _run(request, services.complete_project, _("Project completed."),
         user=request.user, project_id=pk)
    return redirect("projects:detail", pk=pk)


@require_POST
@owner_only
def select(request, pk, application_id):
    get_object_or_404(Project, pk=pk, owner__user=request.user)
    _run(request, services.select_contractor, _("Contractor selected."),
         user=request.user, project_id=pk, application_id=application_id)
    return redirect("projects:detail", pk=pk)


# ------------------------------------------------------------ contractor
@never_cache
@contractor_only
def browse(request):
    form = ProjectFilterForm(request.GET or None)
    projects = services.open_projects().select_related("district")
    if form.is_valid():
        data = form.cleaned_data
        if data["q"]:
            projects = projects.filter(
                Q(name__icontains=data["q"]) | Q(description__icontains=data["q"]))
        if data["district"]:
            projects = projects.filter(district=data["district"])
        if data["skill"]:
            projects = projects.filter(requirements__skill=data["skill"])
        if data["start_from"]:
            projects = projects.filter(start_date__gte=data["start_from"])
    page = Paginator(projects.order_by("start_date", "pk"), 20).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "projects/browse.html",
                  {"form": form, "page": page, "params": params.urlencode()})


@never_cache
@contractor_only
def my_applications(request):
    applications = Application.objects.filter(contractor__user=request.user).select_related(
        "project")
    page = Paginator(applications, 20).get_page(request.GET.get("page"))
    return render(request, "projects/applications.html", {"page": page})


@require_POST
@contractor_only
def withdraw(request, application_id):
    application = get_object_or_404(
        Application, pk=application_id, contractor__user=request.user)
    _run(request, services.withdraw_application, _("Application withdrawn."),
         user=request.user, application_id=application.pk)
    return redirect("projects:applications")


# ------------------------------------------------------------ shared detail page
@never_cache
@role_required(User.Role.OWNER, User.Role.CONTRACTOR)
def detail(request, pk):
    project = get_object_or_404(
        Project.objects.select_related("district", "owner__user"), pk=pk)
    context = {"project": project,
               "requirements": project.requirements.select_related("skill")}

    if request.user.role == User.Role.OWNER:
        if project.owner.user_id != request.user.pk:
            return _not_found()
        context.update(
            is_owner=True,
            can_edit=services.edit_mode(project) != "none",
            applications=project.applications.select_related(
                "contractor__user", "contractor__district"),
            selected=project.applications.filter(status="SELECTED").select_related(
                "contractor__user").first(),
        )
        return render(request, "projects/detail.html", context)

    mine = project.applications.filter(contractor__user=request.user).first()
    if mine is None and not services.open_projects().filter(pk=pk).exists():
        return _not_found()
    form = None
    if mine is None:
        form = ApplicationForm(request.POST or None)
        if request.method == "POST" and form.is_valid():
            try:
                services.apply_to_project(
                    user=request.user, project_id=pk, **form.cleaned_data)
            except services.ProjectError as error:
                form.add_error(None, str(error))
            else:
                messages.success(request, _("Application sent."))
                return redirect("projects:detail", pk=pk)
    if mine and mine.status == "SELECTED" and project.status == "AWARDED":
        # Openings still free for each skill, for the selected contractor.
        context["vacancy_rows"] = [
            (r, max(r.workers_required - committed_seats(r), 0))
            for r in context["requirements"]
        ]
    context.update(mine=mine, form=form)
    return render(request, "projects/detail.html", context)


def _not_found():
    from django.http import Http404

    raise Http404


# ------------------------------------------------------------ admin
@never_cache
@admin_only
def manage_list(request):
    projects = Project.objects.select_related("owner__user", "district")
    page = Paginator(projects, 20).get_page(request.GET.get("page"))
    return render(request, "projects/manage_list.html", {"page": page})


@never_cache
@admin_only
def manage_detail(request, pk):
    project = get_object_or_404(
        Project.objects.select_related("owner__user", "district"), pk=pk)
    form = ReasonForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        _run(request, services.remove_contractor, _("Contractor removed."),
             admin=request.user, project_id=pk, reason=form.cleaned_data["reason"],
             ip=client_ip(request))
        return redirect("projects:manage_detail", pk=pk)
    return render(request, "projects/manage_detail.html", {
        "project": project, "form": form,
        "requirements": project.requirements.select_related("skill"),
        "applications": project.applications.select_related("contractor__user"),
    })
