# Plan

## How I broke the work into sessions

I split the build into seven small, commit-backed sessions (S0 through S6) so the app stayed runnable and testable after every step:

- **S0:** Local PostgreSQL setup (`hiring_dev`, `hiring_test`), Django 5.2 scaffold, custom `accounts.User` model, and freezing the schema/architecture contracts.
- **S1:** Core models, database constraints, admin registration, and the PostgreSQL trigger migration (`0002_events_append_only.py`), verified directly in `psql`.
- **S2:** Security choke points (`accounts/permissions.py`, `pipeline/selectors.py`), Django built-in login/logout, openings CRUD with archive/restore, and applications CRUD.
- **S3:** Pure stage rules (`pipeline/rules.py`), `services.transition()` with `select_for_update()`, timeline, interviewer assignment, feedback events, and an adversarial code review (`R1`).
- **S4:** Server-side search/filters/sorting/pagination, derived stalled alerts with `Exists`/`OuterRef`, and per-item bulk actions.
- **S5:** Formula-guarded CSV export, event-based dashboard metrics, idempotent `seed_demo`, and the automated role-by-route access matrix test (`test_access.py`).
- **S6:** Production deployment on Render + Neon PostgreSQL, seeding the live database, UI/HTMX/dark-mode polish + Reapplicant History, and final documentation.

## What order I built in, and why

I built **schema, constraints, triggers, and access choke points first** (S0–S2) before any feature views. Changing `AUTH_USER_MODEL` after migrating is painful, and having `visible_applications(user)` and `rules.decide()` frozen early meant every later feature (search, bulk, dashboard, CSV) simply reused the same rules instead of reinventing them. I also deployed to Render *before* doing UI polish so any hosting or CSRF issues were caught while the app was still simple.

## Estimated versus actual time

- **Estimated:** ~6.5–7 hours for a lean, plain-HTML version of all 10 goals + deployment + docs.
- **Actual:** ~7.5–8 hours total. Setup took slightly longer due to installing PostgreSQL locally on Windows, and I spent an extra ~1 hour after deployment on the UI upgrade (Tailwind, Chart.js, HTMX live search/dismissal, dark mode, and Reapplicant History) because the core 10 goals and 25 tests finished ahead of schedule.

## What I cut when running short

- **Cut:** Cryptographic hash-chain verification on events, `pg_trgm` trigram search indexes, a separate REST API, and multi-threaded `TransactionTestCase` concurrency tests.
- **Kept:** All 10 core goals, database-level immutability triggers, the full route-by-role access matrix test, injectable `now` timestamps, live deployment, and Reapplicant History.
