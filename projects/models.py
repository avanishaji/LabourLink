from django.db import models


class Project(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        OPEN = "OPEN", "Open"
        AWARDED = "AWARDED", "Awarded"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    owner = models.ForeignKey(
        "accounts.OwnerProfile", on_delete=models.PROTECT, related_name="projects"
    )
    name = models.CharField(max_length=150)
    description = models.TextField()
    district = models.ForeignKey("core.District", on_delete=models.PROTECT, related_name="+")
    address = models.TextField("work address")
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    awarded_application = models.OneToOneField(
        "projects.ContractorApplication",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="awarded_project",
    )
    published_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_date__gte=models.F("start_date")),
                name="project_ends_after_start",
            )
        ]

    def __str__(self):
        return self.name


class ProjectRequirement(models.Model):
    project = models.ForeignKey(Project, on_delete=models.PROTECT, related_name="requirements")
    skill = models.ForeignKey("core.Skill", on_delete=models.PROTECT, related_name="+")
    workers_required = models.PositiveIntegerField()
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["skill__name"]
        constraints = [
            models.UniqueConstraint(fields=["project", "skill"], name="unique_project_skill")
        ]


class ContractorApplication(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = "SUBMITTED", "Submitted"
        SELECTED = "SELECTED", "Selected"
        REJECTED = "REJECTED", "Rejected"
        WITHDRAWN = "WITHDRAWN", "Withdrawn"
        TERMINATED = "TERMINATED", "Terminated"

    project = models.ForeignKey(Project, on_delete=models.PROTECT, related_name="applications")
    contractor = models.ForeignKey(
        "accounts.ContractorProfile", on_delete=models.PROTECT, related_name="applications"
    )
    proposal = models.TextField()
    workforce_capacity = models.PositiveIntegerField()
    experience_note = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.SUBMITTED)
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["project", "contractor"], name="one_application_per_contractor"
            )
        ]
