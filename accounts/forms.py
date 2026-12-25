"""Form checks. The server repeats every check the browser makes."""

from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .models import User, mobile_validator
from .services import PUBLIC_ROLES


class BootstrapMixin:
    """Adds Bootstrap styling to every field."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs["class"] = "form-check-input"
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
