# Decisions

## Decision 1 — Django 5.2 over FastAPI

- **Chose:** Django 5.2 with server-rendered templates.
- **Rejected:** FastAPI + SQLAlchemy + custom sessions/CSRF.
- **Why:** Built-in sessions, password hashing, CSRF middleware, migrations, and admin saved setup time so effort went into database triggers, state-machine correctness, and tests. The trade-off is that Django's ORM lacks composite foreign keys, so interviewer-only panel enforcement uses a PostgreSQL trigger instead.

## Decision 2 — Separate `status` and `archived_at` on `JobOpening`

- **Chose:** Independent `status` (`open` | `closed`) and nullable `archived_at`.
- **Rejected:** A single status enum with an `archived` value.
- **Why:** Restoring an archived opening preserves whether it was originally `open` or `closed`, and archived openings stay hidden and read-only without deleting any applications.

## Decision 3 — Database triggers for timeline immutability

- **Chose:** PostgreSQL `BEFORE UPDATE OR DELETE` and `BEFORE TRUNCATE` triggers in `0002_events_append_only.py`.
- **Rejected:** Application-only discipline (simply omitting edit/delete views).
- **Why:** Even a bug in Python code or an admin action cannot alter history. Proven by raw SQL `UPDATE`/`DELETE` tests in `test_flows.py` and manual `TRUNCATE` testing in `psql`. The honest limit is that a database superuser/table owner can still drop the trigger.

## Decision 4 — `404` instead of `403` for unassigned applications

- **Chose:** `get_object_or_404(visible_applications(request.user), pk=pk)`.
- **Rejected:** Returning `403 Forbidden`.
- **Why:** Returning `404` avoids leaking whether an application ID exists for an opening the interviewer is not assigned to.

## Decision 5 — Derived stall alerts keyed to `stage_entered_at`

- **Chose:** On-demand queryset using `Exists`/`OuterRef` matching `(application, stage_entered_at)`.
- **Rejected:** A stored `alerts` table maintained by a cron job.
- **Why:** When an application advances, `stage_entered_at` changes, so old dismissals automatically stop matching and the alert reappears if the candidate stalls again—zero drift and no background worker.

## Decision 6 — Per-item transactions in bulk actions

- **Chose:** Each item in `bulk_apply()` runs `transition()` in its own `transaction.atomic()` block.
- **Rejected:** Wrapping the entire bulk batch in one outer transaction.
- **Why:** The brief requires partial success with per-candidate reporting; per-item commits guarantee the report always matches what is actually committed in PostgreSQL.

## Decision 7 — Plain HTML templates without JS/HTMX

- **Chose:** Initially chose plain, unstyled Django templates with HTML `<div>` bars on the dashboard and zero HTMX or charting libraries.
- **Rejected:** Tailwind CSS, HTMX, and Chart.js during the initial core build.
- **Why:** To guarantee all 10 core goals, database triggers, tests, and Render deployment finished on time without fighting frontend build tools.
- **Later reversed:** After all 10 goals, 25 tests, and the live Render deployment passed ahead of schedule, I reversed this in commits `e9572bf` and the HTMX/dark-mode commits—adding Tailwind CSS (CDN), Chart.js, HTMX live search and instant alert dismissal, a visual stage stepper, and a dark/light toggle while keeping full-page HTML fallbacks so all server-side rules and tests remain untouched.
