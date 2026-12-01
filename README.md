# Assignment 03 — Hiring Pipeline

## The scenario

Picture a company hiring across several open roles at once — engineering, sales, support — with a
small recruiting team coordinating a growing list of candidates through interviews. Right now,
tracking who applied to what and which stage they have reached lives across a shared spreadsheet, a
handful of personal inboxes, and whatever an interviewer remembers to mention afterward.

The result is predictable. A candidate promised feedback within a week hears nothing for a month
because nobody noticed their application had sat at the same stage the whole time. Two interviewers
each assume the other is following up with the same person, and nobody does. When someone asks how
many people are currently being interviewed for the sales role, the honest answer is to go count by
hand across three different sheets. A candidate who was rejected months ago and reapplies has no
history anyone can find.

They want one shared pipeline: recruiters open positions, move candidates through a defined set of
stages, and see the whole funnel at a glance, while interviewers see just the candidates assigned to
them and leave feedback without needing access to the rest of the pipeline. Anyone should be able to
answer "which candidates are stuck" or "how many are we talking to right now" without tallying
spreadsheets by hand. That is the tool you are building.

## What it must do

Everything below is required. Several of the ten spell out exact rules — what happens on an illegal
move, what a bulk action must report back, when a dismissed alert is allowed to reappear — and those
specifics are the actual ask, not just the bold headline in front of them.

1. **Accounts and roles.** People sign in with an email and password, and there are at least two
roles — a recruiter role and an interviewer role. Recruiters can open and close job openings, add
and edit applications, move candidates through the pipeline, and assign interviewers. Interviewers
can only see applications they are assigned to and leave feedback on them — they cannot change a
candidate's stage or see other openings' pipelines. The difference must be enforced on the server,
not just hidden in the interface.

2. **Job openings.** Recruiters create job openings with a title, a department, a description and a
status, and can edit them later. Openings can be archived and restored. Archiving hides an opening
from the default views without destroying its applications.

3. **Applications inside job openings.** Every application belongs to exactly one job opening and
carries a candidate name, an email, a source, and any notes. Applications can be created and edited.
Opening a job opening shows its applications.

4. **A pipeline with rules.** An application advances *Applied → Screening → Interview → Offer →
Hired*, one stage at a time. It can be marked *Rejected* from any stage, immediately halting its
progress. A rejected application is never deleted — it can be reinstated back to the exact stage it
was rejected from, not reset to Applied. Any attempt to skip a stage forward, such as jumping from
Screening straight to Offer, must be rejected by the server with a message explaining why.

5. **Interview panel.** Any number of interviewers can be assigned to an application, and an
interviewer can be assigned to any number of applications across every opening. Only users with the
interviewer role may be assigned. Every interviewer can see one list of every application they are
on the panel for.

6. **Finding candidates.** One list shows applications across every opening the viewer can see, with
a text search over candidate name and email, filters for job opening, stage and source, sorting by
applied date, stage or last update, and pagination showing the total number of matches. All of this
must happen on the server — do not load every application into the browser and filter there.

7. **Acting on many candidates at once.** Select several applications from the list and bulk-advance
them to the next stage, or bulk-reject them, in one action. Because some selected applications will
not be eligible for the move, the result must report per candidate what succeeded and what was
refused and why, not just fail the whole batch. Separately, export a snapshot of the pipeline —
every open application and its current stage — as a CSV file.

8. **A dashboard.** A landing view shows headline numbers — open positions, active applications,
interviews scheduled this week, hires this month. It also breaks applications down by job opening
and by stage, and charts applications received per week over the last quarter.

9. **History you cannot rewrite.** Every application has a timeline showing when it was created,
every stage change with the old and new stage and who made it, every rejection and reinstatement,
and any feedback interviewers have left. Feedback is part of this timeline. Nothing in it can be
edited or deleted after the fact, including by recruiters.

10. **Stalled-application alerts.** Any application that has sat in the same stage for more than ten
days appears in an alerts area, with a count badge visible in the navigation. A recruiter can
dismiss an alert for a specific application. If that application later advances and then stalls in
its new stage for the same length of time, the alert returns.

## Stretch ideas (optional)

None of these are required, and none substitute for a goal above. If you finish all ten with time
left over, pick whichever of these sounds most useful and build it:

- A public careers page listing open positions.
- Structured interview scorecards per stage.
- Self-service scheduling links for interviews.
- A candidate-facing status portal.
- Resume tagging and search by skill.
- Offer letter generation.
- Source-of-hire reporting.
- An email digest of stalled candidates.
- Referral tracking.


---

## What we are assessing

A working application is table stakes. Almost every serious candidate will produce something that runs, has a login, and roughly does what was asked. That's the floor, not the differentiator.

What actually separates submissions is the record of thinking behind the app: the decisions you made and why, the trade-offs you weighed, what you built first and what you deliberately left out, and whether you can explain any part of your own system when asked. We are hiring for judgement. The app is the evidence for that judgement, not the deliverable in itself.

We also read the code itself for structure and readability, which counts for a small share of the overall score.

## Time budget

Budget about 12 hours total, spent roughly 2 hours a day across a week.

This is not a race. We are not timing you against other candidates, and submitting early scores nothing extra. Twelve hours is a size guide so you know how much to attempt — pace yourself, stop when you're tired, and spend some of that time thinking and documenting, not only typing code.

## Pick any stack you like

Use any language, any framework, any UI library, any ORM, and any database access approach you want. We have no house stack, and no stack scores better than another — this round is not a test of whether you know particular tools.

Use whatever you are fastest and most confident in. Time spent learning something new to impress us is time not spent on the ten goals above, and it will show.

## Using AI is allowed and encouraged

Use AI tools however you want — to scaffold code, debug a stuck problem, write tests, draft documentation, or anything else that helps you move faster. A few things to know about how we treat it:

- We do not penalise AI use, and we make no attempt to detect it.
- We care about whether you understood, directed and verified the output — not about who or what produced the first draft of it.
- `docs/ai-prompts.md` must contain the prompts you actually used, including the ones that produced bad output and what you changed afterwards. If you used no AI at all, say so here and describe how you worked instead — that is assessed the same way.
- Submitting generated code you cannot explain is the single most common way candidates fail this round.

You are accountable for everything in your submission. If a reviewer points at a piece of code and asks why it's there, or why it works the way it does, "the AI wrote it" is not an answer.

## Use git properly

Publish to a public GitHub repository, and commit incrementally as the work actually happens — after each meaningful step, not in one pass at the end.

A repository whose entire history is a single "initial commit" containing a finished app scores zero on git history, and it colours how we read everything else in your submission, however good the app itself is. Your history is how we see the order you built in, where you got stuck, and how the design changed along the way. If it isn't there, we can't assess it, and we won't assume the best.

## What you must commit

Alongside your code, commit these five files under `docs/`. Your zip includes a stub for each with the questions it needs to answer — fill them in as you go, not from memory at the end.

| File | What it must answer |
|------|----------------------|
| `docs/architecture.md` | What the moving pieces are, how they talk to each other, where each one runs, the request path for one representative user action end to end, and what you decided not to build. |
| `docs/schema.md` | Every table's columns and types, which relationships are one-to-many versus many-to-many, which constraints live in the database versus the application, what you deliberately denormalised, and what would break first at 100x the data. |
| `docs/plan.md` | How you split the work into sessions, what order you built in and why, what you estimated versus what it actually took, and what you cut when you ran short. |
| `docs/decisions.md` | At least five real decisions — what you chose, what you rejected, and why — including at least one you later reversed. |
| `docs/ai-prompts.md` | The prompts you actually used, in order, grouped by what you were trying to do, including at least one that produced something wrong and what you did about it. |

## Host it for free

Deploy the whole thing somewhere reachable by URL, using free tiers only.

One combination that works, if you would rather not decide:

- **Database** — a managed service such as Supabase.
- **Server-side code** — Render.
- **Browser-side code** — Vercel.

Deploy in that order: create the database first, give the server its connection details as environment variables, then point the browser-side part at the server's public URL.

This is one option, not a requirement. Any free host is equally acceptable — everything on a single provider, one virtual machine, a container platform, a static host with serverless functions. The choice earns and loses nothing.

Requirements:

- A working live URL.
- Seeded with enough demo data to show the system doing something, not an empty shell.
- Demo credentials for every role recorded in `SUBMISSION.md`.
- Connection strings, keys and passwords kept in environment variables, never in the repository.
- Free tiers often sleep when idle and can take a minute or more to wake. Note it in `SUBMISSION.md` if yours does, so a slow first load is not read as a broken deployment.
- If you cannot get it hosted, submit anyway and record in `SUBMISSION.md` what you tried and where it broke.

## How to submit

Send us:

- The URL of your public GitHub repository.
- The URL of your live, deployed application.
- Your completed `SUBMISSION.md`, committed to the repository.

That's the whole submission. Nothing else to prepare, no separate form.

## What happens next

If your submission clears the bar, we'll set up a short call. We will ask about specific decisions we can see in your repository and its history — why you modelled something a particular way, what a certain commit was fixing, what you'd change if you kept going.

We're telling you this now because it should change how carefully you document as you go. Write `docs/decisions.md` for a version of yourself who has to explain it three weeks from now.

## Scope

The 10 goals stated in this brief are the cutoff. Meet all 10, solidly, and you have a complete submission.

Stretch ideas are optional. They exist for candidates who finish the 10 with time left and want to keep building — they are never required, and they do not make up for a goal you didn't hit. Doing 8 goals well beats doing 10 goals badly. If time is short, finish fewer goals properly rather than leaving all ten half-done.

---

## Running Locally

Prerequisites: Python 3.11+ and a running PostgreSQL instance (required by the PL/pgSQL triggers in `pipeline/migrations/0002_events_append_only.py` and the partial `Lower` unique index in `pipeline/models.py`).

1. Clone the repository and enter the project directory.
2. Create and activate a virtual environment:
   ```bash
   python -m venv .venv
   # Windows PowerShell:
   .venv\Scripts\Activate.ps1
   # macOS / Linux:
   source .venv/bin/activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Create a `.env` file in the repository root (`config/settings.py` calls `load_dotenv()`):
   ```dotenv
   SECRET_KEY=replace-with-a-random-local-secret
   DEBUG=1
   ALLOWED_HOSTS=localhost,127.0.0.1
   DATABASE_URL=postgres://postgres:postgres@localhost:5432/hiring_pipeline
   APP_TIMEZONE=UTC
   ```
5. Create the PostgreSQL database named in `DATABASE_URL`, then run migrations:
   ```bash
   python manage.py migrate
   ```
6. Optionally seed demo data:
   ```bash
   python manage.py seed_demo
   ```
7. Start the development server and open `http://127.0.0.1:8000/login/`:
   ```bash
   python manage.py runserver
   ```

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `SECRET_KEY` | Yes | — | Django cryptographic signing key read from `os.environ["SECRET_KEY"]`. |
| `DATABASE_URL` | Yes | — | PostgreSQL connection URL passed to `dj_database_url.config` (`conn_max_age=0`, `ssl_require=not DEBUG`). |
| `DEBUG` | No | `0` (`False`) | Set to `1`, `true`, or `yes` (case-insensitive) for local development. When false, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, and DB `ssl_require` are `True`. |
| `ALLOWED_HOSTS` | No | empty (`[]`) | Comma-separated hostnames permitted to serve the application. |
| `CSRF_TRUSTED_ORIGINS` | No | empty (`[]`) | Comma-separated origins with scheme (e.g. `https://example.onrender.com`) trusted for CSRF checks. |
| `APP_TIMEZONE` | No | `UTC` | IANA time zone name used for `TIME_ZONE` (with `USE_TZ = True`). |

## Running Tests

Tests require `SECRET_KEY` and `DATABASE_URL` pointing to a PostgreSQL instance where the configured database user can create and drop the test database:

```bash
python manage.py test
```

This runs the 25 test methods across `pipeline/tests/test_rules.py`, `pipeline/tests/test_flows.py`, and `pipeline/tests/test_access.py`.

## Seeding Demo Data

```bash
python manage.py seed_demo
```

Defined in `pipeline/management/commands/seed_demo.py`, the command is idempotent: if any `JobOpening` row already exists, it prints `already seeded` and exits without making changes. On an empty database it creates 2 recruiters, 3 interviewers, 4 job openings (3 open, 1 closed and archived), and 22 back-dated applications covering stalled alerts, dismissed/reappeared alerts, rejections and reinstatements, multi-interviewer assignments, feedback timelines, interviews scheduled this week, and hires this month.

## Demo Credentials

Defined in `pipeline/management/commands/seed_demo.py` (`DEMO_PASSWORD`, `RECRUITER_EMAILS`, `INTERVIEWER_EMAILS`):

| Role | Email | Password |
|------|-------|----------|
| Recruiter | `recruiter1@demo.test` | `demo-password-123` |
| Recruiter | `recruiter2@demo.test` | `demo-password-123` |
| Interviewer | `interviewer1@demo.test` | `demo-password-123` |
| Interviewer | `interviewer2@demo.test` | `demo-password-123` |
| Interviewer | `interviewer3@demo.test` | `demo-password-123` |

## Deployment Summary

1. Provision a managed PostgreSQL database and a Python web service behind an HTTPS reverse proxy (`SECURE_PROXY_SSL_HEADER` is configured).
2. Set `SECRET_KEY`, `DATABASE_URL`, `DEBUG=0`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, and optionally `APP_TIMEZONE` in the host environment.
3. Install pinned dependencies from `requirements.txt` (`pip install -r requirements.txt`).
4. Collect static files into `staticfiles/` for WhiteNoise (`python manage.py collectstatic --noinput`).
5. Apply PostgreSQL migrations (`python manage.py migrate`) and optionally seed demo data (`python manage.py seed_demo`).
6. Launch `gunicorn config.wsgi:application` and verify `GET /healthz/` returns `200 ok`.

## Goal Verification Matrix

| Goal | Where it is enforced | Which test proves it |
|------|----------------------|----------------------|
| 1. Accounts and roles | `accounts/models.py` (`User`, `User.Role`), `accounts/permissions.py` (`require_role`), `pipeline/selectors.py` (`visible_applications`), `pipeline/views.py`, `templates/registration/login.html` | `pipeline/tests/test_access.py` (`AccessMatrixTests.test_all_project_url_names_are_covered_in_expected`, `test_get_routes_access_matrix`, `test_post_routes_denied_cases`); `pipeline/tests/test_flows.py` (`PipelineFlowTests.test_views_enforce_roles_assignments_and_render_timeline_and_panel`) |
| 2. Job openings | `pipeline/models.py` (`JobOpening`, `archived_at`, `Application.job_opening` `on_delete=PROTECT`), `pipeline/forms.py` (`JobOpeningForm`), `pipeline/views.py` (`opening_list`, `opening_create`, `opening_detail`, `opening_edit`, `opening_archive`, `opening_restore`), `pipeline/selectors.py` (`search_applications`) | `pipeline/tests/test_access.py` (`AccessMatrixTests.test_get_routes_access_matrix`, `test_post_routes_denied_cases` cover route permissions); `pipeline/tests/test_flows.py` (`M4SearchAlertBulkTests.test_search_filters_stage_sort_pagination_visibility_and_query_count` verifies archived openings are excluded unless `include_archived=1`; opening create/edit/archive/restore POST bodies have no dedicated functional test) |
| 3. Applications inside job openings | `pipeline/models.py` (`Application`, `one_active_application_per_email_per_opening`), `pipeline/forms.py` (`ApplicationForm`), `pipeline/services.py` (`create_application`), `pipeline/views.py` (`opening_detail`, `application_create`, `application_detail`, `application_edit`) | `pipeline/tests/test_access.py` (`AccessMatrixTests.test_get_routes_access_matrix` covers route access); `pipeline/tests/test_flows.py` (`PipelineFlowTests.test_reinstate_refused_if_duplicate_active_application_exists` exercises `create_application` and per-opening active-email uniqueness; HTTP create/edit POST forms have no dedicated functional test) |
| 4. A pipeline with rules | `pipeline/rules.py` (`STAGES`, `Refusal`, `decide`), `pipeline/models.py` (`rejected_from_stage_matches_stage` `CheckConstraint`), `pipeline/services.py` (`transition` with `select_for_update`), `pipeline/views.py` (`application_move`, `application_reject`, `application_reinstate`) | `pipeline/tests/test_rules.py` (all 10 tests in `DecideRulesTests`); `pipeline/tests/test_flows.py` (`PipelineFlowTests.test_move_reject_and_reinstate_restore_exact_previous_stage`, `test_skip_is_refused_and_leaves_application_and_events_unchanged`, `test_stale_expected_stage_is_refused_with_zero_events`, `test_reinstate_refused_if_duplicate_active_application_exists`, `test_views_enforce_roles_assignments_and_render_timeline_and_panel`) |
| 5. Interview panel | `pipeline/models.py` (`InterviewAssignment`, `unique_application_interviewer`), `pipeline/migrations/0002_events_append_only.py` (`assignment_interviewer_only` trigger), `pipeline/forms.py` (`AssignInterviewerForm`), `pipeline/services.py` (`assign_interviewer`), `pipeline/selectors.py` (`visible_applications`), `pipeline/views.py` (`application_assign`, `my_panel`) | `pipeline/tests/test_flows.py` (`PipelineFlowTests.test_recruiter_cannot_be_assigned_as_interviewer`, `test_assign_interviewer_and_prevent_duplicate_assignment`, `test_views_enforce_roles_assignments_and_render_timeline_and_panel`, `M4SearchAlertBulkTests.test_search_filters_stage_sort_pagination_visibility_and_query_count`) |
| 6. Finding candidates | `pipeline/selectors.py` (`search_applications`, `SORT_FIELDS`, `Paginator`), `pipeline/views.py` (`application_list`) | `pipeline/tests/test_flows.py` (`M4SearchAlertBulkTests.test_search_filters_stage_sort_pagination_visibility_and_query_count`) |
| 7. Acting on many candidates at once | `pipeline/services.py` (`bulk_apply`), `pipeline/selectors.py` (`active_applications`, `export_rows`, `_csv_safe`), `pipeline/views.py` (`bulk_action`, `export_csv`) | `pipeline/tests/test_flows.py` (`M4SearchAlertBulkTests.test_bulk_apply_mixed_outcomes_and_role_enforcement` proves bulk actions); `pipeline/tests/test_access.py` (`AccessMatrixTests.test_get_routes_access_matrix` checks `export_csv` status codes; CSV row contents and `_csv_safe` have no dedicated test) |
| 8. A dashboard | `pipeline/selectors.py` (`dashboard_numbers`, `weekly_counts`), `pipeline/views.py` (`dashboard`) | `pipeline/tests/test_flows.py` (`M5DashboardTests.test_dashboard_numbers_and_weekly_counts_with_fixed_data`); `pipeline/tests/test_access.py` (`AccessMatrixTests.test_get_routes_access_matrix` checks `dashboard` role redirects/200) |
| 9. History you cannot rewrite | `pipeline/models.py` (`ApplicationEvent`), `pipeline/migrations/0002_events_append_only.py` (`application_events_no_update_delete`, `application_events_no_truncate` triggers), `pipeline/services.py` (`append_event`, `add_feedback`), `pipeline/views.py` (`application_detail`, `application_feedback`) | `pipeline/tests/test_flows.py` (`PipelineFlowTests.test_application_events_are_append_only_in_database`, `test_move_reject_and_reinstate_restore_exact_previous_stage`, `test_views_enforce_roles_assignments_and_render_timeline_and_panel`) |
| 10. Stalled-application alerts | `pipeline/models.py` (`AlertDismissal`, `unique_application_stage_dismissal`), `pipeline/selectors.py` (`STALL_DAYS`, `stalled_applications`, `alert_context`), `pipeline/services.py` (`dismiss_alert`), `pipeline/views.py` (`alerts`, `alert_dismiss`), `templates/base.html` | `pipeline/tests/test_flows.py` (`M4SearchAlertBulkTests.test_stalled_alerts_boundaries_dismissal_and_reappearance_on_next_stage`) |
