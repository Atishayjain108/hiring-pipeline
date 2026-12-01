from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.permissions import require_role
from pipeline import services
from pipeline.forms import ApplicationForm, JobOpeningForm
from pipeline.models import JobOpening
from pipeline.selectors import visible_applications

DUPLICATE_EMAIL_ERROR = (
    "An active application with this email already exists for this opening."
)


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
        blocked_reason = (
            "This opening is archived and read-only, so new applications cannot be added."
        )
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
    return render(
        request,
        "pipeline/application_detail.html",
        {"application": application},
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
