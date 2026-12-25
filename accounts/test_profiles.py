from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.models import District, Skill, State

from .models import WorkExperience
from .services import get_profile
from .tests import make_user


class ProfileTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.client.force_login(self.user)
        self.kerala = State.objects.get(name="Kerala")
        self.district = District.objects.get(name="Thrissur")

    def save(self, **changes):
        data = {
            "full_name": "Test Person",
            "email": "",
            "date_of_birth": "2000-01-15",
            "home_state": self.kerala.pk,
            "current_district": self.district.pk,
            "preferred_districts": [self.district.pk],
        }
        data.update(changes)
        return self.client.post(reverse("accounts:profile"), data)

    def test_seed_data(self):
        self.assertEqual(State.objects.count(), 36)
        self.assertEqual(District.objects.filter(state=self.kerala).count(), 14)

    def test_migrant_saves_profile(self):
        self.assertEqual(self.save().status_code, 302)
        profile = get_profile(self.user)
        self.assertEqual(profile.current_district, self.district)
        self.assertEqual(profile.preferred_districts.count(), 1)

    def test_under_18_is_refused(self):
        young = timezone.localdate() - timedelta(days=17 * 365)
        self.assertContains(self.save(date_of_birth=young.isoformat()), "18 or older")
        self.assertIsNone(get_profile(self.user).date_of_birth)

    def test_changing_name_sends_verified_user_back_to_pending(self):
        self.save()
        self.user.verification_status = "VERIFIED"
        self.user.save()
        self.save(full_name="New Name")
        self.user.refresh_from_db()
        self.assertEqual(self.user.verification_status, "PENDING")

    def test_add_skill_once(self):
        skill = Skill.objects.first()
        url = reverse("accounts:skills")
        self.client.post(url, {"skill": skill.pk})
        response = self.client.post(url, {"skill": skill.pk})
        self.assertContains(response, "already added")
        self.assertEqual(get_profile(self.user).skills.count(), 1)

    def test_experience_dates_are_checked(self):
        url = reverse("accounts:experience_add")
        data = {"job_title": "Helper", "start_date": "2025-05-10", "end_date": "2025-05-01"}
        self.assertContains(self.client.post(url, data), "on or after")
        self.assertEqual(WorkExperience.objects.count(), 0)

    def test_cannot_open_another_persons_experience(self):
        other = get_profile(make_user(mobile="9000000009"))
        entry = other.experiences.create(job_title="Mason", start_date="2024-01-01")
        edit = reverse("accounts:experience_edit", args=[entry.pk])
        delete = reverse("accounts:experience_delete", args=[entry.pk])
        self.assertEqual(self.client.get(edit).status_code, 404)
        self.assertEqual(self.client.post(delete).status_code, 404)
        self.assertTrue(WorkExperience.objects.filter(pk=entry.pk).exists())

    def test_contractor_and_owner_profiles_open(self):
        for mobile, role in (("9000000003", "CONTRACTOR"), ("9000000004", "OWNER")):
            self.client.force_login(make_user(mobile=mobile, role=role))
            self.assertEqual(self.client.get(reverse("accounts:profile")).status_code, 200)
            self.assertEqual(self.client.get(reverse("accounts:skills")).status_code, 403)

    def test_admin_has_no_profile_page(self):
        self.client.force_login(make_user(mobile="9000000005", role="ADMIN"))
        self.assertEqual(self.client.get(reverse("accounts:profile")).status_code, 403)
