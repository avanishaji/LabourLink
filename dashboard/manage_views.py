"""Administrator pages."""

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache

from accounts.models import User
from accounts.services import get_profile
from core.permissions import role_required

from .forms import StatusForm, TemporaryPasswordForm
from .models import AdminActivity
from .services import (
    AdminActionError,
    change_account_status,
    client_ip,
    issue_temporary_password,
)

admin_only = role_required(User.Role.ADMIN)


def public_accounts():
    return User.objects.exclude(role=User.Role.ADMIN)


@never_cache
@admin_only
def users(request):
    query = request.GET.get("q", "").strip()
    role = request.GET.get("role", "")
    found = public_accounts().order_by("full_name")
    if query:
        found = found.filter(Q(full_name__icontains=query) | Q(mobile__contains=query))
    if role in User.Role.values:
        found = found.filter(role=role)
    page = Paginator(found, 20).get_page(request.GET.get("page"))
    return render(request, "dashboard/users.html",
                  {"page": page, "query": query, "role": role, "roles": User.Role.choices[:3]})


@never_cache
@admin_only
def user_detail(request, pk):
    person = get_object_or_404(public_accounts(), pk=pk)
    status_form = StatusForm()
    password_form = TemporaryPasswordForm()
    temporary_password = None

    if request.method == "POST":
        try:
            if "identity_checked" in request.POST or "reset" in request.POST:
                password_form = TemporaryPasswordForm(request.POST)
                if password_form.is_valid():
                    # Shown directly on this page, once. Never saved in a message.
                    temporary_password = issue_temporary_password(
                        admin=request.user, user_id=person.pk, ip=client_ip(request))
            else:
                status_form = StatusForm(request.POST)
                if status_form.is_valid():
                    change_account_status(
                        admin=request.user, user_id=person.pk, ip=client_ip(request),
                        **status_form.cleaned_data)
                    messages.success(request, _("Account updated."))
                    return redirect("dashboard:user", pk=person.pk)
        except AdminActionError as error:
            messages.error(request, str(error))

    person.refresh_from_db()
    profile = get_profile(person)
    details = [
        (field.verbose_name.capitalize(), getattr(profile, field.name))
        for field in profile._meta.fields
        if field.name not in ("id", "user") and getattr(profile, field.name) not in (None, "")
    ]
    return render(request, "dashboard/user_detail.html", {
        "person": person, "details": details,
        "documents": person.documents.filter(is_current=True),
        "status_form": status_form, "password_form": password_form,
        "temporary_password": temporary_password,
    })


@never_cache
@admin_only
def activity(request):
    page = Paginator(AdminActivity.objects.select_related("admin"), 20).get_page(
        request.GET.get("page"))
    return render(request, "dashboard/activity.html", {"page": page})
