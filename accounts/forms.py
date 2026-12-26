"""Form checks. The server repeats every check the browser makes."""

from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.models import District, Skill, State

from .models import (
    ContractorProfile,
    MigrantProfile,
    MigrantSkill,
    OwnerProfile,
    User,
    WorkExperience,
    mobile_validator,
)
from .services import PUBLIC_ROLES


class BootstrapMixin:
    """Adds Bootstrap styling to every field."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs["class"] = "form-check-input"
            elif isinstance(widget, forms.CheckboxSelectMultiple):
                continue
            elif isinstance(widget, forms.Select):
                widget.attrs["class"] = "form-select"
            else:
                widget.attrs["class"] = "form-control"


class RegistrationForm(BootstrapMixin, forms.Form):
    role = forms.ChoiceField(
        label=_("I am a"),
        choices=[(role.value, role.label) for role in PUBLIC_ROLES],
    )
    full_name = forms.CharField(label=_("Full name"), min_length=2, max_length=100)
    mobile = forms.CharField(
        label=_("Mobile number"),
        max_length=10,
        validators=[mobile_validator],
        widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "tel"}),
    )
    email = forms.EmailField(label=_("Email (optional)"), required=False, max_length=254)
    password1 = forms.CharField(
        label=_("Password"),
        help_text=_("At least 8 characters. Not only numbers."),
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    password2 = forms.CharField(
        label=_("Type the password again"),
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    consent = forms.BooleanField(
        label=_(
            "I agree that LabourLink stores these details to create my account. "
            "Contact details are shown only after a selection or an accepted offer."
        ),
    )

    def clean_mobile(self):
        mobile = self.cleaned_data["mobile"]
        if User.objects.filter(mobile=mobile).exists():
            raise ValidationError(_("An account with this mobile number already exists."))
        return mobile

    def clean_email(self):
        email = self.cleaned_data.get("email") or None
        if email and User.objects.filter(email__iexact=email).exists():
            raise ValidationError(_("This email is already used."))
        return email

    def clean(self):
        data = super().clean()
        password1 = data.get("password1")
        password2 = data.get("password2")
        if password1 and password2 and password1 != password2:
            self.add_error("password2", _("The two passwords do not match."))
        elif password1:
            candidate = User(
                mobile=data.get("mobile", ""),
                full_name=data.get("full_name", ""),
                email=data.get("email"),
            )
            try:
                validate_password(password1, user=candidate)
            except ValidationError as error:
                self.add_error("password1", error)
        return data


class LoginForm(BootstrapMixin, forms.Form):
    mobile = forms.CharField(
        label=_("Mobile number"),
        max_length=10,
        widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "tel"}),
    )
    password = forms.CharField(
        label=_("Password"),
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )

    # One message for a wrong number, wrong password or lock,
    # so it does not reveal which numbers have accounts.
    failed_message = _(
        "Mobile number or password is incorrect. After 5 wrong attempts "
        "an account is locked for 15 minutes."
    )

    def __init__(self, request=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.request = request
        self.user = None

    def clean(self):
        data = super().clean()
        mobile = data.get("mobile")
        password = data.get("password")
        if not mobile or not password:
            return data

        self.user = authenticate(self.request, username=mobile, password=password)
        if self.user is None:
            account = User.objects.filter(mobile=mobile).first()
            locked = account and account.locked_until and account.locked_until > timezone.now()
            # Told only to someone who knows the correct password.
            if account and not locked and not account.is_active and account.check_password(password):
                raise ValidationError(_("This account is not active. Contact the administrator."))
            raise ValidationError(self.failed_message)
        return data


class ChangePasswordForm(BootstrapMixin, PasswordChangeForm):
    """Django's form: asks for the current password, then the new one twice."""


DATE_WIDGET = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


def years_before(day, years):
    try:
        return day.replace(year=day.year - years)
    except ValueError:  # 29 February
        return day.replace(year=day.year - years, day=28)


class ActiveDistrictsMixin:
    """Only offers districts that are switched on."""

    def limit_districts(self, name):
        self.fields[name].queryset = District.objects.filter(
            is_active=True, state__is_active=True
        )


class AccountDetailsForm(BootstrapMixin, forms.Form):
    full_name = forms.CharField(label=_("Full name"), min_length=2, max_length=100)
    email = forms.EmailField(label=_("Email (optional)"), required=False, max_length=254)

    def __init__(self, *args, user, **kwargs):
        self.user = user
        kwargs.setdefault("initial", {"full_name": user.full_name, "email": user.email})
        super().__init__(*args, **kwargs)

    def clean_email(self):
        email = self.cleaned_data.get("email") or None
        if email and User.objects.filter(email__iexact=email).exclude(pk=self.user.pk).exists():
            raise ValidationError(_("This email is already used."))
        return email


class MigrantProfileForm(ActiveDistrictsMixin, BootstrapMixin, forms.ModelForm):
    preferred_districts = forms.ModelMultipleChoiceField(
        label=_("Where do you want to work?"),
        queryset=District.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = MigrantProfile
        exclude = ["user"]
        widgets = {
            "date_of_birth": DATE_WIDGET,
            "address": forms.Textarea(attrs={"rows": 3}),
            "qualifications": forms.Textarea(attrs={"rows": 3}),
        }
        labels = {
            "emergency_name": _("Emergency contact name"),
            "emergency_mobile": _("Emergency contact mobile"),
            "languages": _("Languages you know"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["home_state"].queryset = State.objects.filter(is_active=True)
        self.limit_districts("current_district")
        self.limit_districts("preferred_districts")
        if self.instance.pk:
            self.initial["preferred_districts"] = list(
                self.instance.preferred_districts.values_list("district_id", flat=True)
            )

    def clean_date_of_birth(self):
        born = self.cleaned_data.get("date_of_birth")
        if born and born > years_before(timezone.localdate(), 18):
            raise ValidationError(_("You must be 18 or older."))
        return born


class ContractorProfileForm(ActiveDistrictsMixin, BootstrapMixin, forms.ModelForm):
    class Meta:
        model = ContractorProfile
        exclude = ["user"]
        widgets = {
            "address": forms.Textarea(attrs={"rows": 3}),
            "description": forms.Textarea(attrs={"rows": 3}),
        }
        labels = {"licence_no": _("Licence number")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.limit_districts("district")


class OwnerProfileForm(ActiveDistrictsMixin, BootstrapMixin, forms.ModelForm):
    class Meta:
        model = OwnerProfile
        exclude = ["user"]
        widgets = {"address": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.limit_districts("district")


class MigrantSkillForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = MigrantSkill
        fields = ["skill", "experience_years", "is_preferred"]
        labels = {
            "experience_years": _("Years of experience (optional)"),
            "is_preferred": _("This is a job I prefer"),
        }

    def __init__(self, *args, migrant, **kwargs):
        super().__init__(*args, **kwargs)
        self.migrant = migrant
        self.fields["skill"].queryset = Skill.objects.filter(is_active=True)

    def clean_skill(self):
        skill = self.cleaned_data["skill"]
        if self.migrant.skills.filter(skill=skill).exists():
            raise ValidationError(_("You have already added this skill."))
        return skill

    def clean_experience_years(self):
        years = self.cleaned_data.get("experience_years")
        if years is not None and years > 60:
            raise ValidationError(_("Enter 60 years or fewer."))
        return years


class WorkExperienceForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = WorkExperience
        exclude = ["migrant"]
        widgets = {
            "start_date": DATE_WIDGET,
            "end_date": DATE_WIDGET,
            "description": forms.Textarea(attrs={"rows": 3}),
        }

    def clean_start_date(self):
        start = self.cleaned_data["start_date"]
        if start > timezone.localdate():
            raise ValidationError(_("The start date cannot be in the future."))
        return start

    def clean(self):
        data = super().clean()
        start, end = data.get("start_date"), data.get("end_date")
        if end and end > timezone.localdate():
            self.add_error("end_date", _("The end date cannot be in the future."))
        elif start and end and end < start:
            self.add_error("end_date", _("The end date must be on or after the start date."))
        return data
