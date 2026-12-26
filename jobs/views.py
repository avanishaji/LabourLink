from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from accounts.models import User
from core.permissions import role_required
from projects.models import ProjectRequirement

from . import services
from .forms import JobSearchForm, VacancyForm
from .models import JobVacancy
from .seats import committed_seats

contractor_only = role_required(User.Role.CONTRACTOR)
RELATED = (
    "requirement__skill",
    "requirement__project__district",
    "contractor_application__contractor__user",
)


def _page(request, items):
    return Paginator(items, 20).get_page(request.GET.get("page"))


# ------------------------------------------------------------ worker
@never_cache
@role_required(User.Role.MIGRANT)
def browse(request):
    form = JobSearchForm(request.GET or None)
    jobs = services.available_vacancies().select_related(*RELATED)
    if form.is_valid():
        data = form.cleaned_data
        if data["q"]:
            jobs = jobs.filter(Q(title__icontains=data["q"]) | Q(description__icontains=data["q"]))
        if data["district"]:
            jobs = jobs.filter(requirement__project__district=data["district"])
        if data["skill"]:
            jobs = jobs.filter(requirement__skill=data["skill"])
        if data["wage_period"]:
            jobs = jobs.filter(wage_period=data["wage_period"])
        if data["min_wage"] is not None:
            jobs = jobs.filter(wage_amount__gte=data["min_wage"])
        if data["start_from"]:
            jobs = jobs.filter(start_date__gte=data["start_from"])
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "jobs/browse.html", {
        "form": form, "page": _page(request, jobs.order_by("apply_by", "pk")),
        "params": params.urlencode(),
    })


@never_cache
@role_required(User.Role.MIGRANT, User.Role.CONTRACTOR)
def detail(request, pk):
    if request.user.role == User.Role.MIGRANT:
        jobs = services.available_vacancies()
    else:
        jobs = services.own_vacancies(request.user)
    vacancy = get_object_or_404(jobs.select_related(*RELATED), pk=pk)
    project = vacancy.requirement.project
    can_manage = (
        request.user.role == User.Role.CONTRACTOR
        and project.status == "AWARDED"
        and project.awarded_application_id == vacancy.contractor_application_id
    )
    return render(request, "jobs/detail.html",
                  {"vacancy": vacancy, "project": project, "can_manage": can_manage})


# ------------------------------------------------------------ contractor
@never_cache
@contractor_only
def mine(request):
    jobs = services.own_vacancies(request.user).select_related(*RELATED)
    return render(request, "jobs/mine.html", {"page": _page(request, jobs)})


def _form_page(request, form, requirement, vacancy=None):
    free = requirement.workers_required - committed_seats(
        requirement, excluding=vacancy.pk if vacancy else None)
    return render(request, "jobs/form.html", {
        "form": form, "requirement": requirement, "free": max(free, 0),
        "project": requirement.project, "vacancy": vacancy,
    })


@never_cache
@contractor_only
def new(request, requirement_id):
    requirement = get_object_or_404(
        ProjectRequirement.objects.select_related("skill", "project"),
        pk=requirement_id,
        project__awarded_application__contractor__user=request.user,
        project__status="AWARDED",
    )
    project = requirement.project
    form = VacancyForm(
        request.POST or None,
        initial={"start_date": project.start_date, "end_date": project.end_date},
    )
    if request.method == "POST" and form.is_valid():
        try:
            vacancy = services.create_vacancy(
                user=request.user, requirement_id=requirement.pk, data=form.cleaned_data)
        except services.JobError as error:
            form.add_error(None, str(error))
        else:
            messages.success(request, _("Vacancy published."))
            return redirect("jobs:detail", pk=vacancy.pk)
    return _form_page(request, form, requirement)


@never_cache
@contractor_only
def edit(request, pk):
    vacancy = get_object_or_404(services.own_vacancies(request.user), pk=pk)
    data = request.POST or None
    # A copy is bound to the form so the saved record is untouched until rules pass.
    form = VacancyForm(data, instance=JobVacancy.objects.get(pk=vacancy.pk))
    if request.method == "POST" and form.is_valid():
        try:
            services.update_vacancy(
                user=request.user, vacancy_id=pk, data=form.cleaned_data)
        except services.JobError as error:
            form.add_error(None, str(error))
        else:
            messages.success(request, _("Vacancy saved."))
            return redirect("jobs:detail", pk=pk)
    return _form_page(request, form, vacancy.requirement, vacancy)


def _change(request, pk, action, success):
    get_object_or_404(services.own_vacancies(request.user), pk=pk)
    try:
        action(user=request.user, vacancy_id=pk)
    except services.JobError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, success)
    return redirect("jobs:detail", pk=pk)


@require_POST
@contractor_only
def close(request, pk):
    return _change(request, pk, services.close_vacancy, _("Vacancy closed."))


@require_POST
@contractor_only
def cancel(request, pk):
    return _change(request, pk, services.cancel_vacancy, _("Vacancy cancelled."))


# ------------------------------------------------------------ admin
@never_cache
@role_required(User.Role.ADMIN)
def manage_list(request):
    jobs = JobVacancy.objects.select_related(*RELATED)
    return render(request, "jobs/manage_list.html", {"page": _page(request, jobs)})
