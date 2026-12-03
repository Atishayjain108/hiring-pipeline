# AI prompts

I used Antigravity as my code builder (always starting a fresh chat per session with a pinned constitution `M0` and strict `ALLOWED FILES` lists) and Codex/ChatGPT strictly as a read-only hostile reviewer (`R1`) on pasted `git diff` outputs. Security choke points (`accounts/permissions.py`, `pipeline/selectors.py`, `pipeline/rules.py`, and the PostgreSQL trigger migration `0002_events_append_only.py`) were written/pasted manually so the builder could not drift on core invariants.

## 1. Data models, constraints, and admin (S1)

### Prompt
Pinned constitution `M0` (Django 5.2, PostgreSQL, server-side roles, single `transition()` writer, `visible_applications()` choke point, append-only events, injectable `now`, strict `ALLOWED FILES`) + `M1` asking for all pipeline models matching `docs/schema.md`, Django 5.2 `CheckConstraint(condition=...)`, conditional `UniqueConstraint` on `(Lower('email'), 'job_opening')`, and admin registration, without writing triggers.

### What you got
`pipeline/models.py`, `accounts/admin.py`, `pipeline/admin.py`, and `0001_initial.py`. `python manage.py check` and `migrate` passed on the first run.

### What you corrected
No code changes needed in `M1`; I then manually created `0002_events_append_only.py` with the PL/pgSQL `UPDATE`/`DELETE`/`TRUNCATE` and interviewer-role triggers and verified `TRUNCATE pipeline_applicationevent;` failed in `psql`.

## 2. Login, openings, and applications CRUD (S2)

### Prompt
`M0` + `M2` instructing the builder to use Django's built-in `LoginView`/`LogoutView`, wire recruiter-only opening CRUD with archive/restore, wire application create/edit/detail using my existing `accounts/permissions.py` and `pipeline/selectors.py`, and add `services.create_application` + `append_event`.

### What you got
Working auth, openings, and applications views and templates. `git grep "Application.objects" pipeline/views.py` and `git grep "csrf_exempt"` both returned empty.

### What you corrected
None; verified manually in the browser and committed.

## 3. Transition service, timeline, panel, feedback + Hostile Review (S3)

### Prompt
- **Builder (`M0` + `M3`):** Implement `services.transition()` with `transaction.atomic()` and `select_for_update()` calling my existing `rules.decide()`, plus panel assignment, feedback events, `my_panel`, and integration tests in `test_flows.py`.
- **Reviewer (`R1` in Codex):** Pasted `git diff HEAD~2` and asked Codex to try to violate all 7 security/correctness rules with exact reproduction steps.

### What you got
All 18 tests passed. However, Codex `R1` (Finding 1.2) flagged that `application_feedback` in `pipeline/views.py` only had `@login_required` and `@require_POST`—it was **missing `@require_role('interviewer')`**. Because recruiters see all applications in `visible_applications()`, a recruiter could POST directly to `/applications/<id>/feedback/` and leave feedback.

### What you corrected
Replaced `@login_required` with `@require_role('interviewer')` on `application_feedback` in `pipeline/views.py`, re-ran the test suite, and committed the fix in `176fe0d` (`fix: enforce interviewer role on feedback endpoint (caught by R1 review)`).

## 4. Search, stalled alerts, and bulk actions (S4)

### Prompt
`M0` + `M4` for SQL-only `search_applications()` (allow-listed sort, `Case`/`When` stage order, `pk` tie-break), `stalled_applications()` using `Exists`/`OuterRef` on `(application, stage_entered_at)`, and `bulk_apply()` running per-item transactions.

### What you got
All 21 tests passed, including 10-day boundary tests, alert return after next stall, and a mixed bulk batch.

### What you corrected
Verified `git grep "datetime.now" pipeline/` returned nothing and committed.

## 5. CSV export, dashboard, seed data, and access matrix (S5)

### Prompt
`M0` + `M5` for a shared `active_applications()` helper, formula-guarded CSV export, event-based dashboard metrics, idempotent `seed_demo` routed through services, and `test_access.py` checking every URL name against every role.

### What you got
25 tests passing and `seed_demo` cleanly creating 22 applications and 92 events.

### What you corrected
Verified `git grep "updated_at" pipeline/selectors.py` only hit the sort allow-list (not hires this month) and committed.

## 6. Production settings, UI polish, and HTMX (S6)

### Prompt
`M0` + `M6` (WhiteNoise, SSL, `CSRF_TRUSTED_ORIGINS`, `README.md`), followed by `U1`/`U2`/`U3` (Tailwind high-contrast UI, Chart.js dashboard, HTMX live search/alert dismissal, Reapplicant History, dark mode toggle).

### What you got
Working production deployment on Render + Neon and 26 passing tests.

### What you corrected
During both `M6` and `U2`, the builder agent violated `M0` by creating stray files (`mo.md` and `m0.md`) in the repository root. I caught both via `git status --short` before committing and deleted them.
