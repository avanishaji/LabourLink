from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.tests import make_user
from core.models import District, Skill
from dashboard.models import AdminActivity

from . import services
from .models import Project

PROPOSAL = "We have a trained team ready for this work."


class ProjectFlowTests(TestCase):
    def setUp(self):
        self.owner = make_user("9000000004", "OWNER", verification_status="VERIFIED")
        self.contractors = [
            make_user(f"900000001{i}", "CONTRACTOR", verification_status="VERIFIED")
            for i in range(3)
        ]
        self.admin = make_user("9000000005", "ADMIN")
        self.skill = Skill.objects.first()

    def data(self, **changes):
        start = timezone.localdate() + timedelta(days=5)
        data = {
            "name": "School building", "description": "New block",
            "district": District.objects.get(name="Thrissur"), "address": "Main road",
            "start_date": start, "end_date": start + timedelta(days=60),
        }
        data.update(changes)
        return data

    def rows(self, number=10):
        return [{"skill": self.skill, "workers_required": number, "notes": ""}]

    def draft(self, owner=None, rows=None):
        return services.create_project(
            user=owner or self.owner, data=self.data(),
            requirements=self.rows() if rows is None else rows)

    def open_project(self):
        project = self.draft()
        services.publish_project(user=self.owner, project_id=project.pk)
        return project

    def apply(self, project, index=0):
        return services.apply_to_project(
            user=self.contractors[index], project_id=project.pk,
            proposal=PROPOSAL, workforce_capacity=12)

    def select(self, project, application):
        services.select_contractor(
            user=self.owner, project_id=project.pk, application_id=application.pk)
        project.refresh_from_db()

    def statuses(self, project):
        return sorted(project.applications.values_list("status", flat=True))

    def test_owner_creates_project_through_the_form(self):
        self.client.force_login(self.owner)
        data = self.data()
        data["district"] = data["district"].pk
        data.update({
            "req-TOTAL_FORMS": "3", "req-INITIAL_FORMS": "0",
            "req-MIN_NUM_FORMS": "0", "req-MAX_NUM_FORMS": "1000",
            "req-0-skill": self.skill.pk, "req-0-workers_required": "4",
        })
        response = self.client.post(reverse("projects:new"), data)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Project.objects.get().requirements.get().workers_required, 4)

    def test_unverified_owner_may_save_a_draft_but_not_publish(self):
        other = make_user("9000000020", "OWNER")
        project = self.draft(owner=other)
        with self.assertRaises(services.ProjectError):
            services.publish_project(user=other, project_id=project.pk)

    def test_tc10_publish_needs_a_requirement(self):
        project = self.draft(rows=[])
        with self.assertRaisesMessage(services.ProjectError, "at least one"):
            services.publish_project(user=self.owner, project_id=project.pk)

    def test_publish_needs_a_start_date_from_today(self):
        project = self.draft()
        Project.objects.update(start_date=timezone.localdate() - timedelta(days=1))
        with self.assertRaises(services.ProjectError):
            services.publish_project(user=self.owner, project_id=project.pk)

    def test_tc11_unverified_contractor_cannot_apply(self):
        project = self.open_project()
        self.contractors[0].verification_status = "PENDING"
        self.contractors[0].save()
        with self.assertRaisesMessage(services.ProjectError, "verified"):
            self.apply(project)

    def test_tc12_contractor_applies_only_once(self):
        project = self.open_project()
        application = self.apply(project)
        services.withdraw_application(user=self.contractors[0], application_id=application.pk)
        with self.assertRaisesMessage(services.ProjectError, "already applied"):
            self.apply(project)
        self.assertEqual(project.applications.count(), 1)

    def test_tc13_selection(self):
        project = self.open_project()
        applications = [self.apply(project, i) for i in range(3)]
        self.select(project, applications[1])
        self.assertEqual(project.status, "AWARDED")
        self.assertEqual(self.statuses(project), ["REJECTED", "REJECTED", "SELECTED"])
        with self.assertRaises(services.ProjectError):
            self.select(project, applications[0])

    def test_suspended_contractor_cannot_be_selected(self):
        project = self.open_project()
        application = self.apply(project)
        self.contractors[0].account_status = "SUSPENDED"
        self.contractors[0].save()
        with self.assertRaisesMessage(services.ProjectError, "not eligible"):
            self.select(project, application)

    def test_after_an_application_only_description_and_address_change(self):
        project = self.open_project()
        self.apply(project)
        services.update_project(
            user=self.owner, project_id=project.pk,
            data=self.data(name="Changed name", description="More detail"),
            requirements=self.rows(99))
        project.refresh_from_db()
        self.assertEqual(project.name, "School building")
        self.assertEqual(project.description, "More detail")
        self.assertEqual(project.requirements.get().workers_required, 10)

    def test_awarded_project_cannot_lose_a_skill(self):
        project = self.open_project()
        self.select(project, self.apply(project))
        with self.assertRaisesMessage(services.ProjectError, "cannot be removed"):
            services.update_project(
                user=self.owner, project_id=project.pk, data=self.data(), requirements=[])

    def test_cancel_open_and_awarded_projects(self):
        project = self.open_project()
        self.apply(project)
        services.cancel_project(user=self.owner, project_id=project.pk, reason="No funds")
        self.assertEqual(self.statuses(project), ["REJECTED"])

        project = self.open_project()
        application = self.apply(project)
        self.select(project, application)
        services.cancel_project(user=self.owner, project_id=project.pk, reason="Stopped")
        project.refresh_from_db()
        self.assertEqual(self.statuses(project), ["TERMINATED"])
        self.assertEqual(project.awarded_application_id, application.pk)

    def test_admin_removes_contractor(self):
        project = self.open_project()
        application = self.apply(project)
        self.select(project, application)
        services.remove_contractor(admin=self.admin, project_id=project.pk, reason="Dispute")
        project.refresh_from_db()
        self.assertEqual((project.status, project.awarded_application), ("OPEN", None))
        self.assertTrue(AdminActivity.objects.filter(action="REMOVE_CONTRACTOR").exists())
        with self.assertRaises(services.ProjectError):
            self.apply(project)

    def test_tc05_migrant_cannot_open_project_pages(self):
        self.client.force_login(make_user("9000000002"))
        for name in ("projects:new", "projects:browse", "projects:mine"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 403)

    def test_tc06_another_owner_gets_not_found(self):
        project = self.open_project()
        self.client.force_login(make_user("9000000020", "OWNER"))
        for name in ("projects:detail", "projects:edit"):
            url = reverse(name, args=[project.pk])
            self.assertEqual(self.client.get(url).status_code, 404)
        url = reverse("projects:cancel", args=[project.pk])
        self.assertEqual(self.client.post(url, {"reason": "x"}).status_code, 404)

    def test_contacts_appear_only_after_selection(self):
        project = self.open_project()
        application = self.apply(project)
        url = reverse("projects:detail", args=[project.pk])
        self.client.force_login(self.contractors[0])
        self.assertNotContains(self.client.get(url), self.owner.mobile)
        self.select(project, application)
        self.assertContains(self.client.get(url), self.owner.mobile)

    def test_pages_open(self):
        project = self.open_project()
        self.apply(project)
        pages = {
            self.owner: [reverse("projects:mine"), reverse("projects:new"),
                         reverse("projects:detail", args=[project.pk]),
                         reverse("projects:edit", args=[project.pk])],
            self.contractors[1]: [reverse("projects:browse") + "?q=School&skill=%d" % self.skill.pk,
                                  reverse("projects:detail", args=[project.pk]),
                                  reverse("projects:applications")],
            self.admin: [reverse("projects:manage_list"),
                         reverse("projects:manage_detail", args=[project.pk])],
        }
        for user, urls in pages.items():
            self.client.force_login(user)
            for url in urls:
                self.assertEqual(self.client.get(url).status_code, 200, url)
