"""Rules for uploading and reviewing documents."""

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from accounts.models import User
from dashboard.services import record_activity
from notifications.services import notify

from .models import IdentificationDocument as Document
from .validators import check_document

KEEP_REJECTED_DAYS = 30


class VerificationError(Exception):
    pass


def allowed_types(user):
    types = [t for t in Document.DocType if t != Document.DocType.BUSINESS_PROOF]
    if user.role == User.Role.CONTRACTOR:
        types.append(Document.DocType.BUSINESS_PROOF)
    return types


def delete_file(document):
    """Remove the file from disk, after the database change has been saved."""
    if not document.file:
        return
    storage, name = document.file.storage, document.file.name
    document.file = ""
    document.save(update_fields=["file"])
    transaction.on_commit(lambda: storage.delete(name))


@transaction.atomic
def upload_document(*, user, doc_type, upload):
    user = User.objects.select_for_update().get(pk=user.pk)
    if doc_type not in allowed_types(user):
        raise VerificationError("You cannot upload this type of document.")
    mime = check_document(upload)
    personal = doc_type != Document.DocType.BUSINESS_PROOF

    # Replace the current file of the same category (personal ID or business proof).
    old = Document.objects.filter(user=user, is_current=True)
    old = (
        old.exclude(doc_type=Document.DocType.BUSINESS_PROOF)
        if personal
        else old.filter(doc_type=Document.DocType.BUSINESS_PROOF)
    )
    for document in old:
        document.is_current = False
        document.save(update_fields=["is_current"])
        delete_file(document)

    document = Document.objects.create(
        user=user,
        doc_type=doc_type,
        file=upload,
        original_name=upload.name[-255:],
        mime=mime,
        size=upload.size,
    )
    # Only a personal ID affects whether the person is verified.
    if personal:
        user.verification_status = User.VerificationStatus.PENDING
        user.save(update_fields=["verification_status"])
    return document


@transaction.atomic
def review_document(*, admin, document_id, approve, reason="", is_aadhaar=False, ip=None):
    if admin.role != User.Role.ADMIN:
        raise VerificationError("Only an administrator can do this.")
    owner_id = Document.objects.values_list("user_id", flat=True).get(pk=document_id)
    owner = User.objects.select_for_update().get(pk=owner_id)
    document = Document.objects.select_for_update().get(pk=document_id)

    if not document.is_current:
        raise VerificationError("The person has uploaded a newer document.")
    if not document.file:
        raise VerificationError("The file has been deleted. Ask for a new upload.")

    changing = document.status != Document.Status.PENDING
    reason = reason.strip()
    if approve and is_aadhaar:
        raise VerificationError("An Aadhaar card must be rejected.")
    if is_aadhaar and not reason:
        reason = "Aadhaar is not accepted. Upload a different government ID."
    if (not approve or changing) and not reason:
        raise VerificationError("Enter a reason.")

    document.status = Document.Status.APPROVED if approve else Document.Status.REJECTED
    document.reviewed_by = admin
    document.reviewed_at = timezone.now()
    document.rejection_reason = "" if approve else reason
    document.save()

    if document.is_personal_id:
        owner.verification_status = (
            User.VerificationStatus.VERIFIED if approve else User.VerificationStatus.REJECTED
        )
        owner.save(update_fields=["verification_status"])
    if is_aadhaar:
        delete_file(document)

    result = "approved" if approve else f"rejected: {reason}"
    notify(
        owner,
        "VERIFICATION",
        f"Your {document.get_doc_type_display()} was {result}",
        link="/documents/",
    )
    action = "APPROVE_DOCUMENT" if approve else "REJECT_DOCUMENT"
    record_activity(admin, action, document, reason=reason, ip=ip)
    return document


@transaction.atomic
def delete_old_rejected_files():
    """Rejected files are deleted after 30 days. The record stays."""
    limit = timezone.now() - timedelta(days=KEEP_REJECTED_DAYS)
    old = Document.objects.filter(
        status=Document.Status.REJECTED, reviewed_at__lt=limit
    ).exclude(file="")
    for document in old:
        delete_file(document)
