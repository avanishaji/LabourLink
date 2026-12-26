from django import forms
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from accounts.forms import BootstrapMixin

from .services import allowed_types
from .validators import check_document


class UploadForm(BootstrapMixin, forms.Form):
    doc_type = forms.ChoiceField(label=_("Document type"))
    file = forms.FileField(
        label=_("File"), help_text=_("PDF, JPG or PNG, up to 2 MB. Aadhaar is not accepted.")
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["doc_type"].choices = [(t.value, t.label) for t in allowed_types(user)]

    def clean_file(self):
        upload = self.cleaned_data["file"]
        check_document(upload)
        return upload


class ReviewForm(BootstrapMixin, forms.Form):
    decision = forms.ChoiceField(
        label=_("Decision"), choices=[("approve", _("Approve")), ("reject", _("Reject"))]
    )
    reason = forms.CharField(
        label=_("Reason (needed to reject or to change a decision)"),
        required=False,
        max_length=500,
        widget=forms.Textarea(attrs={"rows": 3}),
    )
    is_aadhaar = forms.BooleanField(
        label=_("This is an Aadhaar card: reject it and delete the file"), required=False
    )

    def clean(self):
        data = super().clean()
        if data.get("is_aadhaar") and data.get("decision") == "approve":
            raise ValidationError(_("An Aadhaar card must be rejected."))
        return data
