import csv

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import OuterRef, Subquery
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.permissions import require_role
from pipeline import rules, selectors, services
from pipeline.forms import (
    ApplicationForm,
    AssignInterviewerForm,
    FeedbackForm,
    JobOpeningForm,
)
from pipeline.models import Application, InterviewAssignment, JobOpening
from pipeline.selectors import visible_applications

DUPLICATE_EMAIL_ERROR = (
    "An active application with this email already exists for this opening."
)


def _add_result_message(request, result):
    if result.ok:
        messages.success(request, result.message)
    else:
        messages.error(request, result.message)


def healthz(request):
    return HttpResponse("ok", content_type="text/plain")


@require_role("recruiter")
def opening_list(request):
    show_archived = request.GET.get("show_archived") == "1"
    openings = JobOpening.objects.order_by("-created_at")
    if not show_archived:
        openings = openings.filter(archived_at__isnull=True)
    return render(
        request,
        "pipeline/opening_list.html",
        {"openings": openings, "show_archived": show_archived},
    )


@require_role("recruiter")
def opening_create(request):
    if request.method == "POST":
        form = JobOpeningForm(request.POST)
        if form.is_valid():
            now = timezone.now()
            opening = form.save(commit=False)
            opening.created_by = request.user
            opening.created_at = now
            opening.updated_at = now
            opening.save()
            messages.success(request, "Job opening created.")
            return redirect("opening_detail", pk=opening.pk)
    else:
        form = JobOpeningForm()
    return render(request, "pipeline/opening_form.html", {"form": form})


@require_role("recruiter")
def opening_detail(request, pk):
    opening = get_object_or_404(JobOpening, pk=pk)
    # All application reads must start from visible_applications(user).
    applications = (
        visible_applications(request.user)
        .filter(job_opening=opening)
        .order_by("-created_at")
    )
    return render(
        request,
        "pipeline/opening_detail.html",
        {"opening": opening, "applications": applications},
    )


@require_role("recruiter")
def opening_edit(request, pk):
    opening = get_object_or_404(JobOpening, pk=pk)
    if opening.archived_at is not None:
        notice = "This opening is archived and read-only, so it cannot be edited."
        if request.method == "POST":
            messages.error(request, notice)
            return redirect("opening_detail", pk=opening.pk)
        return render(
            request,
            "pipeline/opening_form.html",
            {"opening": opening, "blocked_reason": notice},
        )

    if request.method == "POST":
        form = JobOpeningForm(request.POST, instance=opening)
        if form.is_valid():
            updated = form.save(commit=False)
            updated.updated_at = timezone.now()
            updated.save()
            messages.success(request, "Job opening updated.")
            return redirect("opening_detail", pk=opening.pk)
    else:
        form = JobOpeningForm(instance=opening)
    return render(
        request,
        "pipeline/opening_form.html",
        {"form": form, "opening": opening},
    )


@require_role("recruiter")
@require_POST
def opening_archive(request, pk):
    opening = get_object_or_404(JobOpening, pk=pk)
    if opening.archived_at is None:
        now = timezone.now()
        opening.archived_at = now
        opening.updated_at = now
        opening.save(update_fields=["archived_at", "updated_at"])
        messages.success(request, "Opening archived.")
    return redirect("opening_detail", pk=opening.pk)


@require_role("recruiter")
@require_POST
def opening_restore(request, pk):
    opening = get_object_or_404(JobOpening, pk=pk)
    if opening.archived_at is not None:
        now = timezone.now()
        opening.archived_at = None
        opening.updated_at = now
        opening.save(update_fields=["archived_at", "updated_at"])
        messages.success(request, "Opening restored.")
    return redirect("opening_detail", pk=opening.pk)


@require_role("recruiter")
def application_create(request, pk):
    opening = get_object_or_404(JobOpening, pk=pk)
    if opening.archived_at is not None:
        blocked_reason = "This opening is archived and read-only, so new applications cannot be added."
    elif opening.status == JobOpening.Status.CLOSED:
        blocked_reason = "This opening is closed and is not accepting new applications."
    else:
        blocked_reason = None

    if blocked_reason:
        if request.method == "POST":
            messages.error(request, blocked_reason)
            return redirect("opening_detail", pk=opening.pk)
        return render(
            request,
            "pipeline/application_form.html",
            {"opening": opening, "blocked_reason": blocked_reason},
        )

    if request.method == "POST":
        form = ApplicationForm(request.POST, opening=opening)
        if form.is_valid():
            try:
                application = services.create_application(
                    opening=opening,
                    actor=request.user,
                    data=form.cleaned_data,
                )
            except IntegrityError:
                # Database partial unique index caught a concurrent duplicate active email.
                form.add_error("email", DUPLICATE_EMAIL_ERROR)
            else:
                messages.success(request, "Application created.")
                return redirect("application_detail", pk=application.pk)
    else:
        form = ApplicationForm(opening=opening)

    return render(
        request,
        "pipeline/application_form.html",
        {"form": form, "opening": opening},
    )


@login_required
def application_detail(request, pk):
    application = get_object_or_404(
        visible_applications(request.user).select_related("job_opening", "created_by"),
        pk=pk,
    )
    events = application.events.select_related("actor").order_by("created_at", "id")
    assignments = application.assignments.select_related(
        "interviewer", "assigned_by"
    ).order_by("assigned_at", "id")

    next_stage = None
    next_stage_label = ""
    if application.stage in rules.STAGES:
        stage_index = rules.STAGES.index(application.stage)
        if stage_index + 1 < len(rules.STAGES):
            next_stage = rules.STAGES[stage_index + 1]
            next_stage_label = Application.Stage(next_stage).label

    active_stage = (
        application.rejected_from_stage
        if application.stage == Application.Stage.REJECTED
        else application.stage
    )
    active_idx = (
        rules.STAGES.index(active_stage) if active_stage in rules.STAGES else -1
    )
    stage_steps = []
    for idx, stage_value in enumerate(rules.STAGES):
        if application.stage == Application.Stage.REJECTED:
            if idx < active_idx:
                step_status = "completed"
            elif idx == active_idx:
                step_status = "rejected_at"
            else:
                step_status = "upcoming"
        elif application.stage == Application.Stage.HIRED:
            step_status = "current" if idx == active_idx else "completed"
        else:
            if idx < active_idx:
                step_status = "completed"
            elif idx == active_idx:
                step_status = "current"
            else:
                step_status = "upcoming"
        stage_steps.append(
            {
                "value": stage_value,
                "label": Application.Stage(stage_value).label,
                "status": step_status,
            }
        )

    # Reapplicant history is restricted to recruiters; interviewers must not see other openings.
    prior_apps = (
        selectors.prior_applications(application)
        if request.user.role == "recruiter"
        else []
    )

    return render(
        request,
        "pipeline/application_detail.html",
        {
            "application": application,
            "events": events,
            "assignments": assignments,
            "next_stage": next_stage,
            "next_stage_label": next_stage_label,
            "stage_steps": stage_steps,
            "prior_apps": prior_apps,
            "assign_form": AssignInterviewerForm(),
            "feedback_form": FeedbackForm(),
        },
    )


@require_role("recruiter")
def application_edit(request, pk):
    application = get_object_or_404(
        visible_applications(request.user).select_related("job_opening"),
        pk=pk,
    )
    opening = application.job_opening
    if opening.archived_at is not None:
        blocked_reason = (
            "This opening is archived and read-only, so applications cannot be edited."
        )
        if request.method == "POST":
            messages.error(request, blocked_reason)
            return redirect("application_detail", pk=application.pk)
        return render(
            request,
            "pipeline/application_form.html",
            {
                "opening": opening,
                "application": application,
                "blocked_reason": blocked_reason,
            },
        )

    if request.method == "POST":
        form = ApplicationForm(
            request.POST,
            instance=application,
            opening=opening,
        )
        if form.is_valid():
            updated = form.save(commit=False)
            updated.updated_at = timezone.now()
            try:
                with transaction.atomic():
                    updated.save()
            except IntegrityError:
                form.add_error("email", DUPLICATE_EMAIL_ERROR)
            else:
                messages.success(request, "Application updated.")
                return redirect("application_detail", pk=application.pk)
    else:
        form = ApplicationForm(instance=application, opening=opening)

    return render(
        request,
        "pipeline/application_form.html",
        {"form": form, "opening": opening, "application": application},
    )


@require_role("recruiter")
@require_POST
def application_move(request, pk):
    application = get_object_or_404(visible_applications(request.user), pk=pk)
    result = services.transition(
        application_id=application.pk,
        action="move",
        actor=request.user,
        expected_stage=request.POST.get("expected_stage", ""),
        target=request.POST.get("target_stage", ""),
    )
    _add_result_message(request, result)
    return redirect("application_detail", pk=application.pk)


@require_role("recruiter")
@require_POST
def application_reject(request, pk):
    application = get_object_or_404(visible_applications(request.user), pk=pk)
    result = services.transition(
        application_id=application.pk,
        action="reject",
        actor=request.user,
        expected_stage=request.POST.get("expected_stage", ""),
    )
    _add_result_message(request, result)
    return redirect("application_detail", pk=application.pk)


@require_role("recruiter")
@require_POST
def application_reinstate(request, pk):
    application = get_object_or_404(visible_applications(request.user), pk=pk)
    result = services.transition(
        application_id=application.pk,
        action="reinstate",
        actor=request.user,
        expected_stage=request.POST.get("expected_stage", ""),
    )
    _add_result_message(request, result)
    return redirect("application_detail", pk=application.pk)


@require_role("recruiter")
@require_POST
def application_assign(request, pk):
    application = get_object_or_404(
        visible_applications(request.user).select_related("job_opening"),
        pk=pk,
    )
    form = AssignInterviewerForm(request.POST)
    if form.is_valid():
        result = services.assign_interviewer(
            application=application,
            interviewer=form.cleaned_data["interviewer"],
            assigned_by=request.user,
            scheduled_at=form.cleaned_data["scheduled_at"],
        )
        _add_result_message(request, result)
    else:
        for field_errors in form.errors.values():
            for error in field_errors:
                messages.error(request, error)
    return redirect("application_detail", pk=application.pk)


@require_role("interviewer")
@require_POST
def application_feedback(request, pk):
    # visible_applications limits interviewers to assigned applications (404 otherwise).
    application = get_object_or_404(
        visible_applications(request.user).select_related("job_opening"),
        pk=pk,
    )
    form = FeedbackForm(request.POST)
    if form.is_valid():
        result = services.add_feedback(
            application=application,
            author=request.user,
            body=form.cleaned_data["body"],
            recommendation=form.cleaned_data["recommendation"],
        )
        _add_result_message(request, result)
    else:
        for field_errors in form.errors.values():
            for error in field_errors:
                messages.error(request, error)
    return redirect("application_detail", pk=application.pk)


@require_role("interviewer")
def my_panel(request):
    # Use a subquery for this interviewer's scheduled time so multiple assignments never duplicate rows.
    scheduled_subquery = InterviewAssignment.objects.filter(
        application=OuterRef("pk"),
        interviewer=request.user,
    ).values("scheduled_at")[:1]
    applications = (
        visible_applications(request.user)
        .select_related("job_opening")
        .annotate(scheduled_at=Subquery(scheduled_subquery))
        .order_by("-created_at")
    )
    return render(
        request,
        "pipeline/my_panel.html",
        {"applications": applications},
    )


@require_role("recruiter")
def application_list(request):
    page, total = selectors.search_applications(request.user, request.GET)
    openings = JobOpening.objects.order_by("title")

    query_params = request.GET.copy()
    query_params.pop("page", None)
    query_string = query_params.urlencode()

    current_sort = (request.GET.get("sort") or "applied").strip()
    if current_sort not in ("applied", "stage", "updated"):
        current_sort = "applied"
    current_direction = (request.GET.get("direction") or "").strip()
    if current_direction not in ("asc", "desc"):
        current_direction = "asc" if current_sort == "stage" else "desc"

    template_name = (
        "pipeline/_application_table.html"
        if request.headers.get("HX-Request") == "true"
        else "pipeline/application_list.html"
    )
    return render(
        request,
        template_name,
        {
            "page": page,
            "total": total,
            "openings": openings,
            "stage_choices": Application.Stage.choices,
            "source_choices": Application.Source.choices,
            "q": request.GET.get("q", ""),
            "selected_opening": request.GET.get("opening", ""),
            "selected_stage": request.GET.get("stage", ""),
            "selected_source": request.GET.get("source", ""),
            "current_sort": current_sort,
            "current_direction": current_direction,
            "include_archived": request.GET.get("include_archived") == "1",
            "query_string": query_string,
        },
    )


@require_role("recruiter")
@require_POST
def bulk_action(request):
    action = request.POST.get("action", "")
    if action not in ("move", "reject"):
        messages.error(request, "Invalid bulk action.")
        return redirect("application_list")

    items = []
    for raw_id in request.POST.getlist("application_ids"):
        try:
            application_id = int(raw_id)
        except (TypeError, ValueError):
            continue
        expected_stage = request.POST.get(f"expected_stage_{application_id}", "")
        items.append((application_id, expected_stage))

    results = services.bulk_apply(items, action=action, actor=request.user)
    succeeded_count = sum(1 for result in results if result.ok)
    refused_count = len(results) - succeeded_count
    return render(
        request,
        "pipeline/bulk_result.html",
        {
            "action": action,
            "results": results,
            "succeeded_count": succeeded_count,
            "refused_count": refused_count,
        },
    )


@require_role("recruiter")
def alerts(request):
    stalled = selectors.stalled_applications()
    return render(
        request,
        "pipeline/alerts.html",
        {"applications": stalled, "stall_days": selectors.STALL_DAYS},
    )


@require_role("recruiter")
@require_POST
def alert_dismiss(request, application_id):
    application = get_object_or_404(
        visible_applications(request.user),
        pk=application_id,
    )
    services.dismiss_alert(application, request.user)
    if request.headers.get("HX-Request") == "true":
        return HttpResponse("")
    messages.success(request, f"Alert dismissed for {application.candidate_name}.")
    return redirect("alerts")


@login_required
def dashboard(request):
    # Redirect interviewers to their panel instead of returning 403 on the home URL.
    if request.user.role != "recruiter":
        return redirect("my_panel")

    now = timezone.now()
    numbers = selectors.dashboard_numbers(now=now)
    weekly = selectors.weekly_counts(now=now)
    max_week_count = max((count for _, count in weekly), default=0)

    weekly_bars = [
        {
            "week_start": week_start,
            "count": count,
            "width_pct": round((count / max_week_count) * 100) if max_week_count else 0,
        }
        for week_start, count in weekly
    ]
    stage_rows = [
        {
            "stage": value,
            "label": label,
            "count": numbers["by_stage"].get(value, 0),
        }
        for value, label in Application.Stage.choices
    ]

    return render(
        request,
        "pipeline/dashboard.html",
        {
            "numbers": numbers,
            "stage_rows": stage_rows,
            "weekly_bars": weekly_bars,
        },
    )


@require_role("recruiter")
def export_csv(request):
    now = timezone.now()
    filename_date = timezone.localdate(now).isoformat()
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = (
        f"attachment; filename=pipeline-{filename_date}.csv"
    )
    writer = csv.writer(response)
    for row in selectors.export_rows(now=now):
        writer.writerow(row)
    return response
