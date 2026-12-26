from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache

from accounts.models import User
from core.permissions import role_required
from dashboard.services import client_ip, record_activity

from .forms import ReviewForm, UploadForm
from .models import IdentificationDocument as Document
from .services import (
    VerificationError,
    delete_old_rejected_files,
    review_document,
    upload_document,
)

admin_only = role_required(User.Role.ADMIN)


@never_cache
@role_required(User.Role.MIGRANT, User.Role.CONTRACTOR, User.Role.OWNER)
def my_documents(request):
    form = UploadForm(request.POST or None, request.FILES or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            upload_document(
                user=request.user,
                doc_type=form.cleaned_data["doc_type"],
                upload=form.cleaned_data["file"],
            )
        except (VerificationError, ValidationError) as error:
            form.add_error(None, str(error))
        else:
            messages.success(request, _("Document uploaded."))
            return redirect("verification:mine")
    documents = request.user.documents.filter(is_current=True)
    return render(
        request, "verification/mine.html", {"form": form, "documents": documents}
    )


@never_cache
@login_required
def document_file(request, pk):
    """Only the person who uploaded it, or an admin, may open a document."""
    document = get_object_or_404(Document, pk=pk)
    is_admin = request.user.role == User.Role.ADMIN
    # "Not found", so that others cannot tell whether the file exists.
    if not (is_admin or document.user_id == request.user.pk) or not document.file:
        raise Http404
    try:
        handle = document.file.open("rb")
    except FileNotFoundError:
        raise Http404
    if is_admin:
        record_activity(request.user, "VIEW_DOCUMENT", document, ip=client_ip(request))
    response = FileResponse(handle, content_type=document.mime)
    response["Cache-Control"] = "no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


@never_cache
@admin_only
def queue(request):
    delete_old_rejected_files()
    status = request.GET.get("status", Document.Status.PENDING)
    if status not in Document.Status.values:
        status = Document.Status.PENDING
    documents = Document.objects.filter(status=status, is_current=True).select_related("user")
    return render(
        request,
        "verification/queue.html",
        {"documents": documents.order_by("created_at"), "status": status,
         "statuses": Document.Status.choices},
    )


@never_cache
@admin_only
def review(request, pk):
    document = get_object_or_404(Document.objects.select_related("user"), pk=pk)
    form = ReviewForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            review_document(
                admin=request.user,
                document_id=document.pk,
                approve=form.cleaned_data["decision"] == "approve",
                reason=form.cleaned_data["reason"],
                is_aadhaar=form.cleaned_data["is_aadhaar"],
                ip=client_ip(request),
            )
        except VerificationError as error:
            form.add_error(None, str(error))
        else:
            messages.success(request, _("Decision saved."))
            return redirect("verification:queue")
    return render(request, "verification/review.html", {"document": document, "form": form})
