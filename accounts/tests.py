from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import User

PASSWORD = "Harbour-Lamp-47"


def make_user(mobile="9000000002", role=User.Role.MIGRANT, **extra):
    return User.objects.create_user(
        mobile=mobile,
        password=PASSWORD,
        full_name="Test Person",
        role=role,
        consent_at=timezone.now(),
        consent_version="1.0",
        **extra,
    )


class RegistrationTests(TestCase):
    def post(self, **changes):
        data = {
            "role": "MIGRANT",
            "full_name": "Ramesh Kumar",
            "mobile": "9000000001",
            "email": "",
            "password1": PASSWORD,
            "password2": PASSWORD,
            "consent": "on",
        }
        data.update(changes)
        return self.client.post(reverse("accounts:register"), data, follow=True)

    def test_tc01_register_migrant(self):
        response = self.post()
        user = User.objects.get(mobile="9000000001")
        self.assertEqual(user.verification_status, "UNVERIFIED")
        self.assertIsNone(user.email)
        self.assertNotEqual(user.password, PASSWORD)
        self.assertContains(response, "Worker dashboard")

    def test_tc02_duplicate_mobile_is_refused(self):
        make_user(mobile="9000000001")
        response = self.post()
        self.assertContains(response, "already exists")
        self.assertEqual(User.objects.count(), 1)

    def test_admin_role_cannot_be_registered(self):
        self.post(role="ADMIN")
        self.assertEqual(User.objects.count(), 0)

    def test_consent_is_required(self):
        self.post(consent="")
        self.assertEqual(User.objects.count(), 0)

    def test_weak_password_is_refused(self):
        self.post(password1="12345678", password2="12345678")
        self.assertEqual(User.objects.count(), 0)


class LoginTests(TestCase):
    def login(self, password=PASSWORD, mobile="9000000002", **extra):
        data = {"mobile": mobile, "password": password, **extra}
        return self.client.post(reverse("accounts:login"), data, follow=True)

    def logged_in(self):
        return "_auth_user_id" in self.client.session

    def test_each_role_reaches_its_dashboard(self):
        cases = [
            ("9000000002", User.Role.MIGRANT, "Worker dashboard"),
            ("9000000003", User.Role.CONTRACTOR, "Contractor dashboard"),
            ("9000000004", User.Role.OWNER, "Owner dashboard"),
            ("9000000005", User.Role.ADMIN, "Admin dashboard"),
        ]
        for mobile, role, title in cases:
            make_user(mobile=mobile, role=role)
            self.assertContains(self.login(mobile=mobile), title)
            self.client.logout()

    def test_tc03_five_wrong_passwords_lock_the_account(self):
        user = make_user()
        for _ in range(5):
            self.login(password="wrong-password")
        self.login()
        self.assertFalse(self.logged_in())

        user.refresh_from_db()
        user.locked_until = timezone.now() - timedelta(seconds=1)
        user.save()
        self.login()
        self.assertTrue(self.logged_in())

    def test_admin_site_login_is_also_locked(self):
        make_user(role=User.Role.ADMIN, is_staff=True)
        for _ in range(5):
            self.client.login(username="9000000002", password="wrong-password")
        self.assertFalse(self.client.login(username="9000000002", password=PASSWORD))

    def test_tc04_suspended_user_is_refused(self):
        make_user(account_status=User.AccountStatus.SUSPENDED)
        self.assertContains(self.login(), "not active")
        self.assertFalse(self.logged_in())

    def test_suspension_ends_an_open_session(self):
        user = make_user()
        self.login()
        user.account_status = User.AccountStatus.SUSPENDED
        user.save()
        response = self.client.get(reverse("dashboard:migrant"))
        self.assertEqual(response.status_code, 302)

    def test_tc05_wrong_role_gets_403(self):
        make_user()
        self.login()
        for name in ("contractor", "owner", "admin"):
            response = self.client.get(reverse(f"dashboard:{name}"))
            self.assertEqual(response.status_code, 403)

    def test_dashboard_needs_login(self):
        response = self.client.get(reverse("dashboard:migrant"))
        self.assertIn(reverse("accounts:login"), response.url)

    def test_logout_needs_post(self):
        make_user()
        self.login()
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        self.client.post(reverse("accounts:logout"))
        self.assertFalse(self.logged_in())

    def test_next_cannot_leave_the_site(self):
        make_user()
        response = self.login(next="https://example.com/")
        self.assertContains(response, "Worker dashboard")
