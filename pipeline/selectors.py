from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.paginator import Paginator
from django.db.models import Case, Count, Exists, IntegerField, OuterRef, Q, Value, When
from django.utils import timezone

from pipeline.models import AlertDismissal, Application, ApplicationEvent, JobOpening

STALL_DAYS = 10

# Allow-list mapping (sort_key, direction) to safe ORM order_by expressions.
SORT_FIELDS = {
    ("applied", "asc"): "created_at",
    ("applied", "desc"): "-created_at",
    ("stage", "asc"): "stage_order",
    ("stage", "desc"): "-stage_order",
    ("updated", "asc"): "updated_at",
    ("updated", "desc"): "-updated_at",
}

ACTIVE_STAGES = [
    Application.Stage.APPLIED,
    Application.Stage.SCREENING,
    Application.Stage.INTERVIEW,
    Application.Stage.OFFER,
]


def visible_applications(user):
    if not user.is_authenticated:
        return Application.objects.none()
    if user.role == "recruiter":
        return Application.objects.all()
    return Application.objects.filter(assignments__interviewer=user)


def search_applications(user, params):
    qs = visible_applications(user).select_related("job_opening")

    q = (params.get("q") or "").strip()
    if q:
        qs = qs.filter(Q(candidate_name__icontains=q) | Q(email__icontains=q))

    opening = (params.get("opening") or "").strip()
    if opening:
        try:
            opening_id = int(opening)
        except (TypeError, ValueError):
            qs = qs.none()
        else:
            qs = qs.filter(job_opening_id=opening_id)

    stage = (params.get("stage") or "").strip()
    if stage:
        qs = qs.filter(stage=stage)

    source = (params.get("source") or "").strip()
    if source:
        qs = qs.filter(source=source)

    include_archived = str(params.get("include_archived") or "") == "1"
    if not include_archived:
        qs = qs.filter(job_opening__archived_at__isnull=True)

    sort_key = (params.get("sort") or "applied").strip()
    raw_direction = (params.get("direction") or "").strip()
    if not raw_direction:
        # Pipeline stage reads top-to-bottom by default, while dates default to newest first.
        direction = "asc" if sort_key == "stage" else "desc"
    else:
        direction = raw_direction

    order_expr = SORT_FIELDS.get((sort_key, direction), "-created_at")

    if order_expr in ("stage_order", "-stage_order"):
        qs = qs.annotate(
            stage_order=Case(
                When(stage=Application.Stage.APPLIED, then=Value(0)),
                When(stage=Application.Stage.SCREENING, then=Value(1)),
                When(stage=Application.Stage.INTERVIEW, then=Value(2)),
                When(stage=Application.Stage.OFFER, then=Value(3)),
                When(stage=Application.Stage.HIRED, then=Value(4)),
                When(stage=Application.Stage.REJECTED, then=Value(5)),
                default=Value(6),
                output_field=IntegerField(),
            )
        )

    # Always append pk as a final tie-break so pagination order stays deterministic.
    qs = qs.order_by(order_expr, "pk")

    try:
        page_size = int(params.get("page_size", 25))
    except (TypeError, ValueError):
        page_size = 25
    if page_size < 1:
        page_size = 25
    elif page_size > 100:
        page_size = 100

    paginator = Paginator(qs, page_size)
    page = paginator.get_page(params.get("page"))
    return page, paginator.count


def stalled_applications(now=None):
    if now is None:
        now = timezone.now()
    cutoff = now - timedelta(days=STALL_DAYS)

    dismissed = AlertDismissal.objects.filter(
        application=OuterRef("pk"),
        stage_entered_at=OuterRef("stage_entered_at"),
    )
    return (
        Application.objects.filter(
            stage__in=ACTIVE_STAGES,
            stage_entered_at__lt=cutoff,
            job_opening__archived_at__isnull=True,
        )
        .select_related("job_opening")
        .annotate(is_dismissed=Exists(dismissed))
        .filter(is_dismissed=False)
        .order_by("stage_entered_at", "pk")
    )


def alert_context(request):
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated and user.role == "recruiter":
        return {"alert_count": stalled_applications().count()}
    return {"alert_count": 0}


def active_applications():
    # Terminal stages (hired, rejected) and archived openings are excluded from active pipeline metrics.
    return Application.objects.filter(
        job_opening__archived_at__isnull=True,
    ).exclude(
        stage__in=[Application.Stage.HIRED, Application.Stage.REJECTED],
    )


def _csv_safe(value):
    text = "" if value is None else str(value)
    # Prefix cells starting with formula triggers so spreadsheets treat them as plain text.
    if text.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + text
    return text


def export_rows(now=None):
    if now is None:
        now = timezone.now()

    yield [
        "Application ID",
        "Candidate Name",
        "Email",
        "Job Title",
        "Department",
        "Source",
        "Stage",
        "Stage Entered At",
        "Days in Stage",
        "Interviewers",
        "Created At",
    ]

    applications = (
        active_applications()
        .select_related("job_opening")
        .prefetch_related("assignments__interviewer")
        .order_by("pk")
    )
    for app in applications:
        interviewer_names = sorted(
            assignment.interviewer.get_full_name() or assignment.interviewer.username
            for assignment in app.assignments.all()
        )
        days_in_stage = max(0, (now - app.stage_entered_at).days)
        yield [
            app.pk,
            _csv_safe(app.candidate_name),
            _csv_safe(app.email),
            _csv_safe(app.job_opening.title),
            _csv_safe(app.job_opening.department),
            _csv_safe(app.source),
            _csv_safe(app.stage),
            _csv_safe(app.stage_entered_at.isoformat()),
            days_in_stage,
            _csv_safe("; ".join(interviewer_names)),
            _csv_safe(app.created_at.isoformat()),
        ]


def dashboard_numbers(now=None):
    if now is None:
        now = timezone.now()
    tz = ZoneInfo(settings.TIME_ZONE)
    local_now = timezone.localtime(now, tz)

    open_positions = JobOpening.objects.filter(
        status=JobOpening.Status.OPEN,
        archived_at__isnull=True,
    ).count()

    active_qs = active_applications()
    active_count = active_qs.count()

    week_start_date = local_now.date() - timedelta(days=local_now.date().weekday())
    week_start = datetime.combine(week_start_date, time.min, tzinfo=tz)
    week_end = week_start + timedelta(days=7)
    interviews_this_week = (
        active_qs.filter(
            assignments__scheduled_at__gte=week_start,
            assignments__scheduled_at__lt=week_end,
        )
        .distinct()
        .count()
    )

    month_start = datetime(local_now.year, local_now.month, 1, 0, 0, tzinfo=tz)
    if local_now.month == 12:
        next_month_start = datetime(local_now.year + 1, 1, 1, 0, 0, tzinfo=tz)
    else:
        next_month_start = datetime(local_now.year, local_now.month + 1, 1, 0, 0, tzinfo=tz)

    # Measure hires from immutable stage-change events rather than mutable updated_at timestamps.
    hires_this_month = ApplicationEvent.objects.filter(
        event_type=ApplicationEvent.EventType.STAGE_CHANGED,
        to_stage=Application.Stage.HIRED,
        created_at__gte=month_start,
        created_at__lt=next_month_start,
    ).count()

    active_counts_by_opening = {
        row["job_opening_id"]: row["count"]
        for row in active_qs.values("job_opening_id").annotate(count=Count("id"))
    }
    non_archived_openings = JobOpening.objects.filter(
        archived_at__isnull=True
    ).order_by("title", "pk")
    by_opening = [
        {
            "id": opening.pk,
            "title": opening.title,
            "count": active_counts_by_opening.get(opening.pk, 0),
        }
        for opening in non_archived_openings
    ]

    stage_counts_raw = {
        row["stage"]: row["count"]
        for row in Application.objects.filter(job_opening__archived_at__isnull=True)
        .values("stage")
        .annotate(count=Count("id"))
    }
    by_stage = {
        stage_value: stage_counts_raw.get(stage_value, 0)
        for stage_value, _ in Application.Stage.choices
    }

    return {
        "open_positions": open_positions,
        "active_applications": active_count,
        "interviews_this_week": interviews_this_week,
        "hires_this_month": hires_this_month,
        "by_opening": by_opening,
        "by_stage": by_stage,
    }


def weekly_counts(now=None):
    if now is None:
        now = timezone.now()
    tz = ZoneInfo(settings.TIME_ZONE)
    local_now = timezone.localtime(now, tz)

    current_monday = local_now.date() - timedelta(days=local_now.date().weekday())
    week_starts = [
        current_monday - timedelta(weeks=offset) for offset in range(12, -1, -1)
    ]
    counts_by_week = {week_start: 0 for week_start in week_starts}

    window_start = datetime.combine(week_starts[0], time.min, tzinfo=tz)
    window_end = datetime.combine(current_monday + timedelta(days=7), time.min, tzinfo=tz)
    created_times = Application.objects.filter(
        created_at__gte=window_start,
        created_at__lt=window_end,
    ).values_list("created_at", flat=True)

    for created_at in created_times:
        local_date = timezone.localtime(created_at, tz).date()
        week_start = local_date - timedelta(days=local_date.weekday())
        if week_start in counts_by_week:
            counts_by_week[week_start] += 1

    return [(week_start, counts_by_week[week_start]) for week_start in week_starts]


def prior_applications(application):
    email = (application.email or "").strip().lower()
    if not email:
        return Application.objects.none()
    return (
        Application.objects.filter(email__iexact=email)
        .exclude(pk=application.pk)
        .select_related("job_opening")
        .order_by("-created_at", "-pk")
    )
