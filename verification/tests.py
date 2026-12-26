import shutil
import tempfile
from datetime import timedelta
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.tests import make_user
from dashboard.models import AdminActivity

from .models import IdentificationDocument as Document
from .services import delete_old_rejected_files, review_document, upload_document

PDF = b"%PDF-1.4 made-up test file"


def pdf(name="id.pdf", content=PDF):
    return SimpleUploadedFile(name, content)


class DocumentTests(TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.override = override_settings(PRIVATE_DOCUMENT_ROOT=self.folder)
        self.override.enable()
        self.user = make_user()
        self.admin = make_user(mobile="9000000005", role="ADMIN")

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.folder)

    def upload(self, **kwargs):
        with self.captureOnCommitCallbacks(execute=True):
            return upload_document(
                user=self.user, doc_type=kwargs.get("doc_type", "VOTER_ID"), upload=pdf()
            )

    def review(self, document, approve=True, **kwargs):
        with self.captureOnCommitCallbacks(execute=True):
            review_document(
                admin=self.admin, document_id=document.pk, approve=approve, **kwargs
            )
        self.user.refresh_from_db()

    def test_upload_makes_user_pending_with_random_file_name(self):
        document = self.upload()
        self.user.refresh_from_db()
        self.assertEqual(self.user.verification_status, "PENDING")
        self.assertNotIn("id.pdf", document.file.name)

    def test_tc07_disguised_file_is_rejected(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("verification:mine"),
            {"doc_type": "VOTER_ID", "file": pdf(content=b"MZ a program")},
        )
        self.assertContains(response, "does not match")
        self.assertEqual(Document.objects.count(), 0)

    def test_large_and_wrong_type_files_are_rejected(self):
        self.client.force_login(self.user)
        url = reverse("verification:mine")
        big = pdf(content=b"%PDF-" + b"0" * (2 * 1024 * 1024))
        for upload in (big, pdf(name="id.exe")):
            self.client.post(url, {"doc_type": "VOTER_ID", "file": upload})
        self.assertEqual(Document.objects.count(), 0)

    def test_tc08_only_uploader_and_admin_can_open_a_document(self):
        document = self.upload()
        url = reverse("verification:file", args=[document.pk])
        self.client.force_login(make_user(mobile="9000000003", role="CONTRACTOR"))
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.user)
        response = self.client.get(url)
        self.assertEqual(b"".join(response.streaming_content), PDF)
        self.client.force_login(self.admin)
        b"".join(self.client.get(url).streaming_content)
        self.assertTrue(AdminActivity.objects.filter(action="VIEW_DOCUMENT").exists())

    def test_tc09_approval_verifies_notifies_and_is_audited(self):
        self.review(self.upload())
        self.assertEqual(self.user.verification_status, "VERIFIED")
        self.assertEqual(self.user.notifications.count(), 1)
        self.assertTrue(AdminActivity.objects.filter(action="APPROVE_DOCUMENT").exists())

    def test_rejection_needs_a_reason(self):
        document = self.upload()
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("verification:review", args=[document.pk]), {"decision": "reject"}
        )
        self.assertContains(response, "Enter a reason")
        self.review(document, approve=False, reason="Unreadable")
        self.assertEqual(self.user.verification_status, "REJECTED")

    def test_aadhaar_file_is_deleted_at_once(self):
        document = self.upload()
        path = Path(document.file.path)
        self.review(document, approve=False, is_aadhaar=True)
        self.assertFalse(path.exists())

    def test_new_upload_replaces_file_and_needs_checking_again(self):
        first = self.upload()
        path = Path(first.file.path)
        self.review(first)
        self.upload()
        self.user.refresh_from_db()
        self.assertEqual(self.user.verification_status, "PENDING")
        self.assertFalse(path.exists())
        self.assertEqual(Document.objects.filter(is_current=True).count(), 1)

    def test_business_proof_is_for_contractors_and_does_not_verify(self):
        self.client.force_login(self.user)
        self.client.post(
            reverse("verification:mine"), {"doc_type": "BUSINESS_PROOF", "file": pdf()}
        )
        self.assertEqual(Document.objects.count(), 0)
        self.user = make_user(mobile="9000000003", role="CONTRACTOR")
        self.review(self.upload(doc_type="BUSINESS_PROOF"))
        self.assertEqual(self.user.verification_status, "UNVERIFIED")

    def test_rejected_file_is_deleted_after_30_days(self):
        document = self.upload()
        path = Path(document.file.path)
        self.review(document, approve=False, reason="Unreadable")
        Document.objects.update(reviewed_at=timezone.now() - timedelta(days=31))
        with self.captureOnCommitCallbacks(execute=True):
            delete_old_rejected_files()
        self.assertFalse(path.exists())

    def test_non_admin_cannot_open_the_queue(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("verification:queue")).status_code, 403)
