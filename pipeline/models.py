from django.conf import settings
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone


class JobOpening(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        CLOSED = "closed", "Closed"

    title = models.CharField(max_length=200)
    department = models.CharField(max_length=120, blank=True)
    description = models.TextField(blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.OPEN,
    )
    archived_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
    )
    # Timestamps are passed explicitly via `now` so seed data and tests control time.
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return self.title


class Application(models.Model):
    class Source(models.TextChoices):
        LINKEDIN = "linkedin", "LinkedIn"
        REFERRAL = "referral", "Referral"
        CAREERS_PAGE = "careers_page", "Careers page"
        AGENCY = "agency", "Agency"
        OTHER = "other", "Other"

    class Stage(models.TextChoices):
        APPLIED = "applied", "Applied"
        SCREENING = "screening", "Screening"
        INTERVIEW = "interview", "Interview"
        OFFER = "offer", "Offer"
        HIRED = "hired", "Hired"
        REJECTED = "rejected", "Rejected"

    job_opening = models.ForeignKey(
        JobOpening,
        on_delete=models.PROTECT,
        related_name="applications",
    )
    candidate_name = models.CharField(max_length=200)
    email = models.EmailField()
    source = models.CharField(
        max_length=20,
        choices=Source.choices,
        default=Source.OTHER,
    )
    notes = models.TextField(blank=True)
    stage = models.CharField(
        max_length=20,
        choices=Stage.choices,
        default=Stage.APPLIED,
    )
    rejected_from_stage = models.CharField(
        max_length=20,
        choices=Stage.choices,
        null=True,
        blank=True,
    )
    stage_entered_at = models.DateTimeField(default=timezone.now)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
    )
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(stage="rejected", rejected_from_stage__isnull=False)
                    | (
                        ~models.Q(stage="rejected")
                        & models.Q(rejected_from_stage__isnull=True)
                    )
                ),
                name="rejected_from_stage_matches_stage",
            ),
            models.UniqueConstraint(
                Lower("email"),
                "job_opening",
                condition=~models.Q(stage="rejected"),
                name="one_active_application_per_email_per_opening",
            ),
        ]

    def save(self, *args, **kwargs):
        # Keep stored emails normalized so case/whitespace differences cannot bypass checks.
        if self.email:
            self.email = self.email.strip().lower()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.candidate_name} ({self.job_opening})"


class InterviewAssignment(models.Model):
    application = models.ForeignKey(
        Application,
        on_delete=models.PROTECT,
        related_name="assignments",
    )
    interviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="assignments",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="+",
    )
    assigned_at = models.DateTimeField(default=timezone.now)
    scheduled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["application", "interviewer"],
                name="unique_application_interviewer",
            ),
        ]

    def __str__(self):
        return f"{self.interviewer} -> {self.application}"


class ApplicationEvent(models.Model):
    class EventType(models.TextChoices):
        CREATED = "created", "Created"
        STAGE_CHANGED = "stage_changed", "Stage changed"
        REJECTED = "rejected", "Rejected"
        REINSTATED = "reinstated", "Reinstated"
        ASSIGNED = "assigned", "Assigned"
        FEEDBACK_ADDED = "feedback_added", "Feedback added"

    application = models.ForeignKey(
        Application,
        on_delete=models.PROTECT,
        related_name="events",
    )
    event_type = models.CharField(
        max_length=20,
        choices=EventType.choices,
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="+",
    )
    from_stage = models.CharField(
        max_length=20,
        choices=Application.Stage.choices,
        null=True,
        blank=True,
    )
    to_stage = models.CharField(
        max_length=20,
        choices=Application.Stage.choices,
        null=True,
        blank=True,
    )
    body = models.TextField(blank=True)
    recommendation = models.CharField(max_length=50, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f"{self.application}: {self.event_type}"


class AlertDismissal(models.Model):
    application = models.ForeignKey(
        Application,
        on_delete=models.PROTECT,
        related_name="dismissals",
    )
    stage_entered_at = models.DateTimeField()
    dismissed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="+",
    )
    dismissed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["application", "stage_entered_at"],
                name="unique_application_stage_dismissal",
            ),
        ]

    def __str__(self):
        return f"Dismissed alert for {self.application}"
