from django import forms
from django.utils.translation import gettext_lazy as _

from accounts.forms import DATE_WIDGET, BootstrapMixin
from core.models import District, Skill

from .models import JobVacancy
from .services import FIELDS


class VacancyForm(BootstrapMixin, forms.ModelForm):
    hours_per_day = forms.IntegerField(label=_("Hours per day"), min_value=1, max_value=12)
    openings = forms.IntegerField(label=_("Openings"), min_value=1)
    wage_amount = forms.DecimalField(
        label=_("Wage (₹)"), min_value=1, max_digits=10, decimal_places=2
    )

    class Meta:
        model = JobVacancy
        fields = list(FIELDS)
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "conditions": forms.Textarea(attrs={"rows": 3}),
            "start_date": DATE_WIDGET,
            "end_date": DATE_WIDGET,
            "apply_by": DATE_WIDGET,
        }


class JobSearchForm(BootstrapMixin, forms.Form):
    q = forms.CharField(label=_("Search"), required=False)
    district = forms.ModelChoiceField(
        label=_("District"), queryset=District.objects.filter(is_active=True), required=False
    )
    skill = forms.ModelChoiceField(
        label=_("Skill"), queryset=Skill.objects.filter(is_active=True), required=False
    )
    wage_period = forms.ChoiceField(
        label=_("Paid"), required=False,
        choices=[("", _("Any"))] + list(JobVacancy.WagePeriod.choices),
    )
    min_wage = forms.DecimalField(label=_("Minimum wage (₹)"), required=False, min_value=0)
    start_from = forms.DateField(label=_("Starts on or after"), required=False, widget=DATE_WIDGET)
