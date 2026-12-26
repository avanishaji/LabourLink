from django.test import TestCase
from django.urls import reverse

from accounts.tests import PASSWORD, make_user

from .models import AdminActivity


class AccountControlTests(TestCase):
    def setUp(self):
        self.admin = make_user(mobile="9000000005", role="ADMIN")
        self.user = make_user()
        self.client.force_login(self.admin)
        self.url = reverse("dashboard:user", args=[self.user.pk])

    def status(self, action, reason="Test reason"):
        self.client.post(self.url, {"action": action, "reason": reason})
        self.user.refresh_from_db()
        return self.user.account_status

    def test_suspend_reactivate_deactivate(self):
        self.assertEqual(self.status("SUSPEND"), "SUSPENDED")
        self.assertEqual(self.status("REACTIVATE"), "ACTIVE")
        self.assertEqual(self.status("DEACTIVATE"), "DEACTIVATED")
        self.assertEqual(self.status("REACTIVATE"), "DEACTIVATED")
        self.assertEqual(AdminActivity.objects.count(), 3)

    def test_reason_is_required(self):
        self.assertEqual(self.status("SUSPEND", reason=""), "ACTIVE")

    def test_temporary_password_must_be_changed(self):
        response = self.client.post(self.url, {"identity_checked": "on", "reset": "1"})
        temporary = response.context["temporary_password"]
        self.client.logout()
        self.client.post(
            reverse("accounts:login"), {"mobile": "9000000002", "password": temporary}
        )
        response = self.client.get(reverse("dashboard:migrant"))
        self.assertRedirects(response, reverse("accounts:password"))
        new = "River-Stone-83"
        self.client.post(
            reverse("accounts:password"),
            {"old_password": temporary, "new_password1": new, "new_password2": new},
        )
        self.assertEqual(self.client.get(reverse("dashboard:migrant")).status_code, 200)

    def test_change_password_needs_the_current_one(self):
        self.client.force_login(self.user)
        self.client.post(
            reverse("accounts:password"),
            {"old_password": "wrong", "new_password1": "River-Stone-83",
             "new_password2": "River-Stone-83"},
        )
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(PASSWORD))

    def test_only_admin_can_use_these_pages(self):
        self.client.force_login(self.user)
        for url in (reverse("dashboard:users"), self.url, reverse("dashboard:activity")):
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_admin_pages_open(self):
        for name in ("dashboard:admin", "dashboard:users", "dashboard:activity",
                     "verification:queue", "notifications:inbox"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_cannot_open_another_persons_notification(self):
        notice = self.admin.notifications.create(type="X", message="Private")
        self.client.force_login(self.user)
        url = reverse("notifications:open", args=[notice.pk])
        self.assertEqual(self.client.post(url).status_code, 404)
