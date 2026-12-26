from django import forms
from django.utils.translation import gettext_lazy as _

from accounts.forms import BootstrapMixin


class StatusForm(BootstrapMixin, forms.Form):
    action = forms.ChoiceField(
        label=_("Action"),
        choices=[("SUSPEND", _("Suspend")), ("REACTIVATE", _("Reactivate")),
                 ("DEACTIVATE", _("Deactivate"))],
    )
    reason = forms.CharField(label=_("Reason"), max_length=500,
                             widget=forms.Textarea(attrs={"rows": 2}))


class TemporaryPasswordForm(BootstrapMixin, forms.Form):
    identity_checked = forms.BooleanField(
        label=_("I called the registered mobile number and checked the profile details")
    )
