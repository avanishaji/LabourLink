from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.tests import make_user
from core.models import District, Skill
from projects import services as projects

from . import services
from .models import JobVacancy


class VacancyTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.owner = make_user("9000000004", "OWNER", verification_status="VERIFIED")
        self.contractor = make_user("9000000010", "CONTRACTOR", verification_status="VERIFIED")
        self.other = make_user("9000000011", "CONTRACTOR", verification_status="VERIFIED")
        self.admin = make_user("9000000005", "ADMIN")
        self.migrant = make_user("9000000002")
        self.skill = Skill.objects.get(name="Masonry")
        self.project = projects.create_project(
            user=self.owner, data=self.project_data(),
            requirements=[{"skill": self.skill, "workers_required": 10, "notes": ""}])
        projects.publish_project(user=self.owner, project_id=self.project.pk)
        self.award(self.contractor)
        self.requirement = self.project.requirements.get()

    def project_data(self, **changes):
        data = {
            "name": "School building", "description": "New block",
            "district": District.objects.get(name="Thrissur"), "address": "Secret lane 7",
            "start_date": self.today + timedelta(days=10),
            "end_date": self.today + timedelta(days=60),
        }
        data.update(changes)
        return data

    def award(self, contractor):
        application = projects.apply_to_project(
            user=contractor, project_id=self.project.pk,
            proposal="We have a trained team ready for this work.", workforce_capacity=10)
        projects.select_contractor(
            user=self.owner, project_id=self.project.pk, application_id=application.pk)
        self.project.refresh_from_db()

    def data(self, **changes):
        data = {
            "title": "Mason wanted", "description": "Brick work", "openings": 8,
            "wage_amount": 900, "wage_period": "DAY", "hours_per_day": 8,
            "conditions": "Six days a week", "accommodation": True, "food": False,
            "start_date": self.today + timedelta(days=12),
            "end_date": self.today + timedelta(days=40),
            "apply_by": self.today + timedelta(days=11),
        }
        data.update(changes)
        return data

    def create(self, user=None, **changes):
        return services.create_vacancy(
            user=user or self.contractor, requirement_id=self.requirement.pk,
            data=self.data(**changes))

    def test_contractor_creates_vacancy_through_the_form(self):
        self.client.force_login(self.contractor)
        url = reverse("jobs:new", args=[self.requirement.pk])
        self.assertContains(self.client.get(url), "10")
        response = self.client.post(url, self.data(accommodation="on", food=""))
        self.assertEqual(response.status_code, 302)
        vacancy = JobVacancy.objects.get()
        self.assertEqual(vacancy.contractor_application, self.project.awarded_application)

    def test_tc14_openings_cannot_exceed_the_skill_cap(self):
        self.create(openings=8)
        with self.assertRaisesMessage(services.JobError, "Only 2"):
            self.create(openings=3)
        self.create(openings=2)

    def test_closed_and_cancelled_vacancies_free_unfilled_openings(self):
        first = self.create(openings=10)
        services.close_vacancy(user=self.contractor, vacancy_id=first.pk)
        second = self.create(openings=10)
        services.cancel_vacancy(user=self.contractor, vacancy_id=second.pk)
        self.create(openings=10)

    def test_dates_must_be_valid(self):
        bad = [
            {"end_date": self.today + timedelta(days=90)},
            {"start_date": self.today + timedelta(days=5),
             "apply_by": self.today + timedelta(days=4)},
            {"apply_by": self.today + timedelta(days=13)},
            {"apply_by": self.today - timedelta(days=1)},
        ]
        for changes in bad:
            with self.assertRaises(services.JobError):
                self.create(**changes)
        self.assertEqual(JobVacancy.objects.count(), 0)

    def test_only_the_verified_selected_contractor_can_create(self):
        with self.assertRaises(services.JobError):
            self.create(user=self.other)
        self.contractor.verification_status = "PENDING"
        self.contractor.save()
        with self.assertRaisesMessage(services.JobError, "verified"):
            self.create()

    def test_owner_cannot_lower_requirement_below_committed_or_move_project(self):
        self.create(openings=8)
        rows = [{"skill": self.skill, "workers_required": 5, "notes": ""}]
        with self.assertRaisesMessage(projects.ProjectError, "between 8"):
            projects.update_project(
                user=self.owner, project_id=self.project.pk,
                data=self.project_data(), requirements=rows)
        rows[0]["workers_required"] = 8
        projects.update_project(
            user=self.owner, project_id=self.project.pk,
            data=self.project_data(district=District.objects.get(name="Kollam")),
            requirements=rows)
        self.project.refresh_from_db()
        self.assertEqual(self.project.district.name, "Thrissur")

    def test_completing_closes_and_cancelling_cancels(self):
        vacancy = self.create()
        projects.complete_project(user=self.owner, project_id=self.project.pk)
        vacancy.refresh_from_db()
        self.assertEqual(vacancy.status, "CLOSED")

    def test_cancelled_project_cancels_vacancies(self):
        vacancy = self.create()
        projects.cancel_project(user=self.owner, project_id=self.project.pk, reason="Stop")
        vacancy.refresh_from_db()
        self.assertEqual(vacancy.status, "CANCELLED")

    def test_new_contractor_cannot_reach_old_vacancies(self):
        vacancy = self.create()
        projects.remove_contractor(admin=self.admin, project_id=self.project.pk, reason="Dispute")
        self.award(self.other)
        vacancy.refresh_from_db()
        self.assertEqual(vacancy.status, "CANCELLED")
        url = reverse("jobs:detail", args=[vacancy.pk])
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.contractor)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_worker_search_and_filters(self):
        self.create()
        self.client.force_login(self.migrant)
        url = reverse("jobs:browse")
        match = {"q": "Brick", "skill": self.skill.pk, "wage_period": "DAY", "min_wage": 800,
                 "district": self.project.district.pk}
        self.assertContains(self.client.get(url, match), "Mason wanted")
        for miss in ({"min_wage": 1000}, {"wage_period": "MONTH"}, {"q": "driver"}):
            self.assertNotContains(self.client.get(url, miss), "Mason wanted")

    def test_worker_sees_no_address_or_contact(self):
        vacancy = self.create()
        self.client.force_login(self.migrant)
        response = self.client.get(reverse("jobs:detail", args=[vacancy.pk]))
        self.assertContains(response, "Thrissur")
        self.assertNotContains(response, "Secret lane 7")
        self.assertNotContains(response, self.contractor.mobile)

    def test_expired_and_suspended_vacancies_are_hidden(self):
        vacancy = self.create()
        self.assertEqual(services.available_vacancies().count(), 1)
        JobVacancy.objects.update(apply_by=self.today - timedelta(days=1))
        self.assertEqual(services.available_vacancies().count(), 0)
        JobVacancy.objects.update(apply_by=vacancy.apply_by)
        self.contractor.account_status = "SUSPENDED"
        self.contractor.save()
        self.assertEqual(services.available_vacancies().count(), 0)

    def test_pages_and_permissions(self):
        vacancy = self.create()
        project_url = reverse("projects:detail", args=[self.project.pk])
        allowed = {
            self.contractor: [project_url, reverse("jobs:mine"),
                              reverse("jobs:detail", args=[vacancy.pk]),
                              reverse("jobs:edit", args=[vacancy.pk])],
            self.admin: [reverse("jobs:manage_list")],
        }
        for user, urls in allowed.items():
            self.client.force_login(user)
            for url in urls:
                self.assertEqual(self.client.get(url).status_code, 200, url)
        self.client.force_login(self.other)
        self.assertEqual(
            self.client.get(reverse("jobs:edit", args=[vacancy.pk])).status_code, 404)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse("jobs:browse")).status_code, 403)
