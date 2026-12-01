from dataclasses import dataclass

from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.models import User
from pipeline import rules
from pipeline.models import (
    AlertDismissal,
    Application,
    ApplicationEvent,
    InterviewAssignment,
)


@dataclass
class Result:
    ok: bool
    application_id: int
    candidate_name: str
    from_stage: str | None
    to_stage: str | None
    code: str
    message: str


def _failure_result(application_id, candidate_name, from_stage, code, message):
    return Result(
        ok=False,
        application_id=application_id,
        candidate_name=candidate_name,
        from_stage=from_stage,
        to_stage=None,
        code=code,
        message=message,
    )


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


def transition(application_id, action, actor, expected_stage, target=None, now=None):
    if now is None:
        now = timezone.now()

    with transaction.atomic():
        # Lock the row so two concurrent clicks cannot both read the old stage and overwrite each other.
        application = (
            Application.objects.select_for_update()
            .select_related("job_opening")
            .filter(pk=application_id)
            .first()
        )
        if application is None:
            return _failure_result(
                application_id=application_id,
                candidate_name="",
                from_stage=None,
                code="not_found",
                message="Application not found.",
            )

        if application.job_opening.archived_at is not None:
            return _failure_result(
                application_id=application.pk,
                candidate_name=application.candidate_name,
                from_stage=application.stage,
                code="opening_archived",
                message="This opening is archived and read-only, so applications cannot be moved.",
            )

        # Reject stale submissions when someone else already changed the stage after the page loaded.
        if application.stage != expected_stage:
            return _failure_result(
                application_id=application.pk,
                candidate_name=application.candidate_name,
                from_stage=application.stage,
                code="stale",
                message=(
                    f"This page is out of date: {application.candidate_name} is now in "
                    f"{application.stage}, not {expected_stage}."
                ),
            )

        decision = rules.decide(
            current=application.stage,
            rejected_from=application.rejected_from_stage,
            action=action,
            target=target,
        )
        if isinstance(decision, rules.Refusal):
            return _failure_result(
                application_id=application.pk,
                candidate_name=application.candidate_name,
                from_stage=application.stage,
                code=decision.code,
                message=decision.message,
            )

        if action == "reinstate":
            duplicate_exists = (
                Application.objects.filter(
                    job_opening=application.job_opening,
                    email__iexact=application.email,
                )
                .exclude(pk=application.pk)
                .exclude(stage=Application.Stage.REJECTED)
                .exists()
            )
            if duplicate_exists:
                return _failure_result(
                    application_id=application.pk,
                    candidate_name=application.candidate_name,
                    from_stage=application.stage,
                    code="duplicate_active_application",
                    message=(
                        f"Cannot reinstate {application.candidate_name}: another active "
                        "application with this email already exists for this opening."
                    ),
                )

        old_stage = application.stage
        new_stage = decision

        if action == "move":
            application.stage = new_stage
            application.stage_entered_at = now
            event_type = ApplicationEvent.EventType.STAGE_CHANGED
            message = f"Moved {application.candidate_name} from {old_stage} to {new_stage}."
        elif action == "reject":
            application.rejected_from_stage = old_stage
            application.stage = Application.Stage.REJECTED
            application.stage_entered_at = now
            event_type = ApplicationEvent.EventType.REJECTED
            message = f"Rejected {application.candidate_name} (was {old_stage})."
        elif action == "reinstate":
            application.stage = new_stage
            application.rejected_from_stage = None
            application.stage_entered_at = now
            event_type = ApplicationEvent.EventType.REINSTATED
            message = f"Reinstated {application.candidate_name} to {new_stage}."
        else:
            raise ValueError(f"Unknown transition action: {action}")

        application.updated_at = now
        application.save(
            update_fields=[
                "stage",
                "rejected_from_stage",
                "stage_entered_at",
                "updated_at",
            ]
        )
        append_event(
            application=application,
            event_type=event_type,
            actor=actor,
            now=now,
            from_stage=old_stage,
            to_stage=new_stage,
        )
        return Result(
            ok=True,
            application_id=application.pk,
            candidate_name=application.candidate_name,
            from_stage=old_stage,
            to_stage=new_stage,
            code="",
            message=message,
        )


def assign_interviewer(application, interviewer, assigned_by, scheduled_at=None, now=None):
    if now is None:
        now = timezone.now()

    if application.job_opening.archived_at is not None:
        return _failure_result(
            application_id=application.pk,
            candidate_name=application.candidate_name,
            from_stage=application.stage,
            code="opening_archived",
            message="This opening is archived and read-only, so interviewers cannot be assigned.",
        )

    # Check the role in Python so callers receive a clean refusal instead of a DB trigger error.
    if interviewer.role != User.Role.INTERVIEWER:
        return _failure_result(
            application_id=application.pk,
            candidate_name=application.candidate_name,
            from_stage=application.stage,
            code="not_interviewer",
            message="Only users with the interviewer role can be assigned.",
        )

    with transaction.atomic():
        if InterviewAssignment.objects.filter(
            application=application,
            interviewer=interviewer,
        ).exists():
            return _failure_result(
                application_id=application.pk,
                candidate_name=application.candidate_name,
                from_stage=application.stage,
                code="already_assigned",
                message=f"{interviewer.username} is already assigned to this application.",
            )

        try:
            # Use a savepoint so a concurrent unique-constraint error does not poison the transaction.
            with transaction.atomic():
                InterviewAssignment.objects.create(
                    application=application,
                    interviewer=interviewer,
                    assigned_by=assigned_by,
                    assigned_at=now,
                    scheduled_at=scheduled_at,
                )
        except IntegrityError:
            return _failure_result(
                application_id=application.pk,
                candidate_name=application.candidate_name,
                from_stage=application.stage,
                code="already_assigned",
                message=f"{interviewer.username} is already assigned to this application.",
            )

        body = f"Assigned {interviewer.username}"
        if scheduled_at is not None:
            body += f" (scheduled for {scheduled_at:%Y-%m-%d %H:%M})"
        append_event(
            application=application,
            event_type=ApplicationEvent.EventType.ASSIGNED,
            actor=assigned_by,
            now=now,
            body=body,
        )

    return Result(
        ok=True,
        application_id=application.pk,
        candidate_name=application.candidate_name,
        from_stage=application.stage,
        to_stage=application.stage,
        code="",
        message=f"Assigned {interviewer.username} to {application.candidate_name}.",
    )


def add_feedback(application, author, body, recommendation="", now=None):
    if now is None:
        now = timezone.now()

    if application.job_opening.archived_at is not None:
        return _failure_result(
            application_id=application.pk,
            candidate_name=application.candidate_name,
            from_stage=application.stage,
            code="opening_archived",
            message="This opening is archived and read-only, so feedback cannot be added.",
        )

    clean_body = (body or "").strip()
    clean_recommendation = (recommendation or "").strip()
    if not clean_body:
        return _failure_result(
            application_id=application.pk,
            candidate_name=application.candidate_name,
            from_stage=application.stage,
            code="empty_feedback",
            message="Feedback cannot be empty.",
        )

    append_event(
        application=application,
        event_type=ApplicationEvent.EventType.FEEDBACK_ADDED,
        actor=author,
        now=now,
        body=clean_body,
        recommendation=clean_recommendation,
    )
    return Result(
        ok=True,
        application_id=application.pk,
        candidate_name=application.candidate_name,
        from_stage=application.stage,
        to_stage=application.stage,
        code="",
        message="Feedback added.",
    )


def bulk_apply(items, action, actor, now=None):
    if now is None:
        now = timezone.now()

    if action not in ("move", "reject"):
        raise ValueError(f"Unknown bulk action: {action}")

    # Deduplicate IDs while preserving caller order and capping the batch at 200 items.
    seen_ids = set()
    unique_items = []
    for application_id, expected_stage in items:
        if application_id in seen_ids:
            continue
        seen_ids.add(application_id)
        unique_items.append((application_id, expected_stage))
        if len(unique_items) == 200:
            break

    results = []
    # Run each transition in its own transaction so one refusal never rolls back valid items.
    for application_id, expected_stage in unique_items:
        target = None
        if action == "move" and expected_stage in rules.STAGES:
            stage_index = rules.STAGES.index(expected_stage)
            if stage_index + 1 < len(rules.STAGES):
                target = rules.STAGES[stage_index + 1]

        results.append(
            transition(
                application_id=application_id,
                action=action,
                actor=actor,
                expected_stage=expected_stage,
                target=target,
                now=now,
            )
        )
    return results


def dismiss_alert(application, user, now=None):
    if now is None:
        now = timezone.now()

    # Keyed by (application, stage_entered_at) so advancing to a later stage surfaces a new alert.
    dismissal, _ = AlertDismissal.objects.get_or_create(
        application=application,
        stage_entered_at=application.stage_entered_at,
        defaults={
            "dismissed_by": user,
            "dismissed_at": now,
        },
    )
    return dismissal
