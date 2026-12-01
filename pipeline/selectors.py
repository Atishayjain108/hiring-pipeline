from datetime import timedelta

from django.core.paginator import Paginator
from django.db.models import Case, Exists, IntegerField, OuterRef, Q, Value, When
from django.utils import timezone

from pipeline.models import AlertDismissal, Application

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
