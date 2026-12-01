# Architecture

Answer each of these, in your own words, once the system has taken real shape.

- What are the moving pieces, and how do they talk to each other?
- Where does each piece run?
- What is the request path for one representative user action, end to end?
- What did you decide *not* to build, and why?


CONTRACT: names below are fixed. Do not rename.

Stack: Django 5.2, PostgreSQL, Django templates, no JavaScript framework.

accounts/permissions.py
  require_role(role)               decorator: login required, wrong role -> 403

pipeline/rules.py                  pure functions, no database
  STAGES = ['applied','screening','interview','offer','hired']
  Refusal(code, message)
  decide(current, rejected_from, action, target=None) -> new stage str | Refusal
  refusal codes: skip_not_allowed, backward_not_allowed, unknown_stage,
  terminal_stage, application_rejected, already_rejected, not_rejected

pipeline/services.py               all writes
  Result(ok, application_id, candidate_name, from_stage, to_stage, code, message)
  append_event(application, event_type, actor, now, from_stage=None, to_stage=None,
               body='', recommendation='')
  create_application(opening, actor, data, now=None) -> Application
  transition(application_id, action, actor, expected_stage, target=None, now=None) -> Result
      extra refusal codes: stale, opening_archived, duplicate_active_application, not_found
      the ONLY code that writes stage, rejected_from_stage or stage_entered_at
  bulk_apply(items, action, actor, now=None) -> list[Result]   # items = [(application_id, expected_stage)]
  assign_interviewer(application, interviewer, assigned_by, scheduled_at=None, now=None)
  add_feedback(application, author, body, recommendation='', now=None)
  dismiss_alert(application, user, now=None)

pipeline/selectors.py              all reads
  STALL_DAYS = 10
  visible_applications(user) -> QuerySet      every application read starts here
  search_applications(user, params) -> (page, total)
  stalled_applications(now=None) -> QuerySet
  dashboard_numbers(now=None) -> dict
  weekly_counts(now=None) -> list of (week_start, count), 13 weeks, zeros included
  export_rows(now=None) -> iterator of rows for the CSV

Url names and paths
  login /login/            logout /logout/ (POST)         healthz /healthz/
  dashboard /              (recruiter; interviewer is redirected to my_panel)
  my_panel /panel/
  opening_list /openings/            opening_create /openings/new/
  opening_detail /openings/<id>/     opening_edit /openings/<id>/edit/
  opening_archive /openings/<id>/archive/ (POST)   opening_restore /openings/<id>/restore/ (POST)
  application_create /openings/<id>/applications/new/
  application_list /applications/    application_detail /applications/<id>/
  application_edit /applications/<id>/edit/
  application_move /applications/<id>/move/ (POST)       application_reject (POST) .../reject/
  application_reinstate (POST) .../reinstate/             application_assign (POST) .../assign/
  application_feedback (POST) .../feedback/
  bulk_action /applications/bulk/ (POST)       export_csv /export/pipeline.csv
  alerts /alerts/       alert_dismiss /alerts/<application_id>/dismiss/ (POST)

Expected status per route (used by test_access.py)
  anonymous: 302 redirect to /login/ for everything except login and healthz (200)
  interviewer: my_panel 200; dashboard 302; application_detail and application_feedback
    200/302 only if assigned, otherwise 404; every other route 403
  recruiter: GET pages 200; successful POST 302

Security rules: roles enforced on the server; interviewers get 404 for applications they
are not assigned to; every POST form contains the CSRF token; SQL is parameterised;
times come from the `now` argument; no secrets in the repository.