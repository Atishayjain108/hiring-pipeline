# Submission

## Links

- **GitHub repository:** https://github.com/Atishayjain108/hiring-pipeline
- **Live application:** https://hiring-pipeline-65ab.onrender.com

## Notes for the reviewer

- **Cold starts:** The app is hosted on Render's free tier backed by Neon PostgreSQL. After a period of inactivity, the first request can take 30–50 seconds to wake up. You can hit `/healthz/` to confirm the server is awake (it returns `ok`).
- **Pre-seeded scenarios:** The live database is seeded via `python manage.py seed_demo` (routed through the service layer, not raw SQL) with 22 applications across 14 weeks, including:
  - A candidate stalled 12 days in Screening (alert visible).
  - A stalled candidate whose alert was dismissed (hidden).
  - A candidate who was dismissed, advanced, and stalled again in the next stage (alert returned).
  - A candidate rejected from Interview and reinstated to Interview.
  - A candidate rejected and awaiting a decision.
  - Overlapping interviewer panels with interviews scheduled this week, two hires this month, and feedback on multiple timelines.
- **UI & Dark Mode:** The app works with standard server-rendered HTML and adds progressive HTMX live search/alert dismissal, Chart.js on the dashboard, a visual stage stepper, and a light/dark theme toggle in the navbar.

## Demo credentials

| Role | Email | Password |
|------|-------|----------|
| Recruiter | `recruiter1@demo.test` (also `recruiter2@demo.test`) | `demo-password-123` |
| Interviewer | `interviewer1@demo.test` (also `interviewer2@demo.test`, `interviewer3@demo.test`) | `demo-password-123` |

## Stack

| Layer | What you used | Why |
|-------|---------------|-----|
| Frontend | Django Templates, Tailwind CSS (CDN), HTMX 2.0 (CDN), Chart.js (CDN) | Keeps authorization and HTML rendering on the server with zero frontend build step, while still giving live search, instant alert dismissal, and a clean dashboard chart. |
| Backend | Python, Django 5.2 | Built-in sessions, password hashing, CSRF middleware, migrations, and admin saved setup time so I could focus on state-machine correctness, database triggers, and tests. |
| Database | PostgreSQL (local for dev/tests, Neon in production) | Needed real PostgreSQL for append-only event triggers (`UPDATE`/`DELETE`/`TRUNCATE`), conditional unique indexes, `CheckConstraint`, and `SELECT ... FOR UPDATE` row locks. |
| Hosting | Render (Gunicorn + WhiteNoise) + Neon PostgreSQL | Free-tier, environment-variable driven, and auto-deploys cleanly from `main`. |

## Goal checklist

| # | Goal | Status | Notes |
|---|------|--------|-------|
| 1 | Roles & server-side permissions | Done | Enforced via `@require_role` and `visible_applications(user)` (`404` for unassigned apps). Proven by an automated route-by-role matrix test (`test_access.py`) that fails if any route is unlisted. |
| 2 | Job openings & archiving | Done | Create, edit, open/close, archive/restore. Archived openings are hidden by default and read-only without deleting applications. |
| 3 | Applications & duplicate guard | Done | Create/edit inside one opening. Conditional `UniqueConstraint` blocks duplicate active emails per opening while allowing reapplication after rejection. |
| 4 | Pipeline stage state machine | Done | Pure `rules.decide()` + single `services.transition()` with `select_for_update()`. Skips refused with next valid stage; reject from any stage; reinstate restores exact previous stage. |
| 5 | Interview panel & feedback | Done | Many-to-many assignment; interviewer-only enforced in both service and a PostgreSQL trigger. Interviewers have a `My Panel` view and append-only feedback events. |
| 6 | Server-side search, filters, sort & pagination | Done | All filtering/sorting happens in SQL (`Case`/`When` for pipeline stage order, allow-listed sort keys, `pk` tie-break, pagination with total, HTMX live updates). |
| 7 | Bulk actions & CSV export | Done | Per-item transactions with per-candidate results and stale-stage protection (`expected_stage`). CSV export uses the shared active definition and neutralises formula injection (`=`, `+`, `-`, `@`). |
| 8 | Recruiter dashboard | Done | 4 KPI cards (hires counted from immutable events, interviews this week from `scheduled_at`), by-opening and by-stage breakdowns, and a 13-week Chart.js trend. |
| 9 | Immutable application timeline | Done | Append-only `ApplicationEvent` enforced by PostgreSQL `BEFORE UPDATE OR DELETE` and `BEFORE TRUNCATE` triggers, proven by raw SQL tests in `test_flows.py`. |
| 10 | Stalled application alerts | Done | Derived strictly `> 10` days query; dismissal keyed to `(application, stage_entered_at)` so alerts automatically return if the candidate stalls again after advancing. |

*(Extra built: Recruiter-only **Reapplicant History** on the application detail page.)*

## How much time did you actually spend?

Roughly 7 to 8 hours across December 1–3, split into focused sessions (setup & contracts, models & DB triggers, auth & CRUD, transitions & panel, search/alerts/bulk, CSV/dashboard/seed, deployment, and a final UI/HTMX polish pass).

## What would you do next, with another 12 hours?

- Add multi-threaded `TransactionTestCase` concurrency tests to stress-test simultaneous stage moves and reinstatements under load.
- Add PostgreSQL Row-Level Security (RLS) as defense in depth alongside `visible_applications()`.
- Switch `/applications/` from offset pagination to keyset pagination and add `pg_trgm` GIN indexes for faster text search at scale.
- Split `scheduled_at` out of `InterviewAssignment` into a dedicated `Interview` table so one interviewer can be scheduled for multiple rounds with the same candidate.
- Add login rate limiting and a password reset flow.

## What are you least happy with in this codebase, and why?

- **Service-layer authorization:** Right now, role checks live on the views (`@require_role`) and visibility is enforced via `visible_applications()` in views, while `services.transition()` trusts the caller. A future internal caller or management command could call a service without checking the actor's role unless we also enforce authorization inside the service layer.
- **CDN dependencies for UI:** Loading Tailwind CSS, HTMX, and Chart.js from CDNs saved build complexity, but it means styling and interactivity depend on external CDNs at runtime.
