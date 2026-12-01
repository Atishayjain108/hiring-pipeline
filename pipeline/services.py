from django.db import transaction
from django.utils import timezone

from pipeline.models import Application, ApplicationEvent


def append_event(
    application,
    event_type,
    actor,
    now,
    from_stage=None,
    to_stage=None,
    body="",
    recommendation="",
):
    return ApplicationEvent.objects.create(
        application=application,
        event_type=event_type,
        actor=actor,
        from_stage=from_stage,
        to_stage=to_stage,
        body=body,
        recommendation=recommendation,
        created_at=now,
    )


def create_application(opening, actor, data, now=None):
    if now is None:
        now = timezone.now()

    with transaction.atomic():
        application = Application.objects.create(
            job_opening=opening,
            candidate_name=data["candidate_name"],
            email=data["email"].strip().lower(),
            source=data.get("source", Application.Source.OTHER),
            notes=data.get("notes", ""),
            stage=Application.Stage.APPLIED,
            rejected_from_stage=None,
            stage_entered_at=now,
            created_by=actor,
            created_at=now,
            updated_at=now,
        )
        append_event(
            application=application,
            event_type=ApplicationEvent.EventType.CREATED,
            actor=actor,
            now=now,
            to_stage=Application.Stage.APPLIED,
        )
    return application
