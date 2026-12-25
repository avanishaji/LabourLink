"""Profile pages. Each person can only see and change their own records."""

from django.contrib import messages
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from core.permissions import role_required

from .forms import (
    AccountDetailsForm,
    ContractorProfileForm,
    MigrantProfileForm,
    MigrantSkillForm,
    OwnerProfileForm,
    WorkExperienceForm,
)
from .models import User
from .services import get_profile, save_profile

PROFILE_FORMS = {
    User.Role.MIGRANT: MigrantProfileForm,
    User.Role.CONTRACTOR: ContractorProfileForm,
    User.Role.OWNER: OwnerProfileForm,
}

migrant_only = role_required(User.Role.MIGRANT)


@never_cache
@role_required(*PROFILE_FORMS)
def profile(request):
    record = get_profile(request.user)
    data = request.POST or None
    account_form = AccountDetailsForm(data, user=request.user)
    profile_form = PROFILE_FORMS[request.user.role](data, instance=record)

    if request.method == "POST":
        # Check both forms so that every error is shown at once.
        account_ok = account_form.is_valid()
        profile_ok = profile_form.is_valid()
        if account_ok and profile_ok:
            save_profile(
                user=request.user,
                profile_form=profile_form,
                full_name=account_form.cleaned_data["full_name"],
                email=account_form.cleaned_data["email"],
                preferred_districts=profile_form.cleaned_data.get("preferred_districts"),
            )
            messages.success(request, _("Your profile has been saved."))
            return redirect("accounts:profile")

    return render(
        request,
        "accounts/profile.html",
        {"account_form": account_form, "profile_form": profile_form},
    )


@never_cache
@migrant_only
def skills(request):
    migrant = get_profile(request.user)
    form = MigrantSkillForm(request.POST or None, migrant=migrant)
    if request.method == "POST" and form.is_valid():
        record = form.save(commit=False)
        record.migrant = migrant
        try:
            with transaction.atomic():
                record.save()
        except IntegrityError:  # double click
            pass
        messages.success(request, _("Skill added."))
        return redirect("accounts:skills")
    return render(
        request,
        "accounts/skills.html",
        {"form": form, "skills": migrant.skills.select_related("skill")},
    )


@require_POST
@migrant_only
def skill_remove(request, pk):
    # Looking only in the person's own list means others get "not found".
    get_object_or_404(get_profile(request.user).skills, pk=pk).delete()
    messages.success(request, _("Skill removed."))
    return redirect("accounts:skills")


@require_POST
@migrant_only
def skill_preferred(request, pk):
    record = get_object_or_404(get_profile(request.user).skills, pk=pk)
    record.is_preferred = not record.is_preferred
    record.save(update_fields=["is_preferred"])
    return redirect("accounts:skills")


@never_cache
@migrant_only
def experience_list(request):
    migrant = get_profile(request.user)
    return render(
        request, "accounts/experience.html", {"experiences": migrant.experiences.all()}
    )


@never_cache
@migrant_only
def experience_edit(request, pk=None):
    migrant = get_profile(request.user)
    record = get_object_or_404(migrant.experiences, pk=pk) if pk else None
    form = WorkExperienceForm(request.POST or None, instance=record)
    if request.method == "POST" and form.is_valid():
        saved = form.save(commit=False)
        saved.migrant = migrant
        saved.save()
        messages.success(request, _("Work experience saved."))
        return redirect("accounts:experience")
    return render(request, "accounts/experience_form.html", {"form": form})


@require_POST
@migrant_only
def experience_delete(request, pk):
    get_object_or_404(get_profile(request.user).experiences, pk=pk).delete()
    messages.success(request, _("Work experience deleted."))
    return redirect("accounts:experience")
