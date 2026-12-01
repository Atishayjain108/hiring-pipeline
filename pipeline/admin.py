from django.contrib import admin

from pipeline.models import (
    AlertDismissal,
    Application,
    ApplicationEvent,
    InterviewAssignment,
    JobOpening,
)


@admin.register(JobOpening)
class JobOpeningAdmin(admin.ModelAdmin):
    list_display = ("title", "department", "status", "archived_at", "created_by", "created_at")
    list_filter = ("status", "department")
    search_fields = ("title", "department")


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = (
        "candidate_name",
        "email",
        "job_opening",
        "stage",
        "source",
        "stage_entered_at",
    )
    list_filter = ("stage", "source", "job_opening")
    search_fields = ("candidate_name", "email")


@admin.register(InterviewAssignment)
class InterviewAssignmentAdmin(admin.ModelAdmin):
    list_display = ("application", "interviewer", "assigned_by", "assigned_at", "scheduled_at")
    list_filter = ("interviewer",)


@admin.register(ApplicationEvent)
class ApplicationEventAdmin(admin.ModelAdmin):
    list_display = ("application", "event_type", "actor", "from_stage", "to_stage", "created_at")
    list_filter = ("event_type",)


@admin.register(AlertDismissal)
class AlertDismissalAdmin(admin.ModelAdmin):
    list_display = ("application", "stage_entered_at", "dismissed_by", "dismissed_at")
