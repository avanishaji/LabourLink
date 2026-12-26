from django import forms
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from accounts.forms import DATE_WIDGET, BootstrapMixin
from core.models import District, Skill

from .models import Project


class ProjectForm(BootstrapMixin, forms.ModelForm):
    name = forms.CharField(label=_("Project name"), min_length=5, max_length=150)

    class Meta:
        model = Project
        fields = ["name", "description", "district", "address", "start_date", "end_date"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "address": forms.Textarea(attrs={"rows": 2}),
            "start_date": DATE_WIDGET,
            "end_date": DATE_WIDGET,
        }

    def __init__(self, *args, editable, **kwargs):
        super().__init__(*args, **kwargs)
        keep = Q(is_active=True, state__is_active=True)
        if self.instance.district_id:
            keep |= Q(pk=self.instance.district_id)
        self.fields["district"].queryset = District.objects.filter(keep)
        for name, field in self.fields.items():
            field.disabled = name not in editable  # posted values are then ignored


class RequirementForm(BootstrapMixin, forms.Form):
    skill = forms.ModelChoiceField(label=_("Skill"), queryset=Skill.objects.filter(is_active=True))
    workers_required = forms.IntegerField(label=_("Workers needed"), min_value=1, max_value=1000)
    notes = forms.CharField(label=_("Notes (optional)"), required=False, max_length=300)


class BaseRequirementFormSet(forms.BaseFormSet):
    def __init__(self, *args, used_skills=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.used_skills = used_skills

    def add_fields(self, form, index):
        super().add_fields(form, index)
        form.fields["skill"].queryset = Skill.objects.filter(
            Q(is_active=True) | Q(pk__in=self.used_skills)
        )
        if "DELETE" in form.fields:
            form.fields["DELETE"].label = _("Remove this skill")
            form.fields["DELETE"].widget.attrs["class"] = "form-check-input"

    def rows(self):
        return [
            f.cleaned_data
            for f in self.forms
            if f.cleaned_data and not f.cleaned_data.get("DELETE")
        ]


def requirement_formset(data, project, mode):
    existing = list(project.requirements.all()) if project.pk else []
    cls = forms.formset_factory(
        RequirementForm, formset=BaseRequirementFormSet, extra=3, can_delete=mode == "all"
    )
    return cls(
        data,
        prefix="req",
        used_skills=[r.skill_id for r in existing],
        initial=[
            {"skill": r.skill_id, "workers_required": r.workers_required, "notes": r.notes}
            for r in existing
        ],
    )


class ApplicationForm(BootstrapMixin, forms.Form):
    proposal = forms.CharField(
        label=_("Your proposal"), min_length=20, max_length=2000,
        widget=forms.Textarea(attrs={"rows": 5}),
    )
    workforce_capacity = forms.IntegerField(label=_("How many workers can you bring?"), min_value=1)
    experience_note = forms.CharField(
        label=_("Relevant experience (optional)"), required=False, max_length=1000,
        widget=forms.Textarea(attrs={"rows": 3}),
    )


class ReasonForm(BootstrapMixin, forms.Form):
    reason = forms.CharField(
        label=_("Reason"), max_length=500, widget=forms.Textarea(attrs={"rows": 2})
    )


class ProjectFilterForm(BootstrapMixin, forms.Form):
    q = forms.CharField(label=_("Keyword"), required=False)
    district = forms.ModelChoiceField(
        label=_("District"), queryset=District.objects.filter(is_active=True), required=False
    )
    skill = forms.ModelChoiceField(
        label=_("Skill"), queryset=Skill.objects.filter(is_active=True), required=False
    )
    start_from = forms.DateField(label=_("Starts on or after"), required=False, widget=DATE_WIDGET)
