# Schema
CONTRACT: names below are fixed. Do not rename.

All timestamps are set explicitly from a `now` value passed into functions
(default timezone.now()). No auto_now and no auto_now_add anywhere, so seed data
can be back-dated and tests can control time.

accounts.User (extends AbstractUser)
  role: 'recruiter' | 'interviewer' (default 'interviewer')
  username holds the lower-cased email; the login form labels it Email

pipeline.JobOpening
  title, department, description, status ('open' | 'closed'), archived_at (null),
  created_by (User), created_at, updated_at

pipeline.Application
  job_opening (FK, related_name='applications', on_delete=PROTECT)
  candidate_name, email (stored lower-case), source
  ('linkedin' | 'referral' | 'careers_page' | 'agency' | 'other'), notes
  stage: 'applied' | 'screening' | 'interview' | 'offer' | 'hired' | 'rejected'
  rejected_from_stage (null), stage_entered_at
  created_by (User), created_at, updated_at
  DB constraints: stage and rejected_from_stage consistency; one non-rejected
  application per (job_opening, lower(email))

pipeline.InterviewAssignment
  application (FK, related_name='assignments'), interviewer (FK User, related_name='assignments'),
  assigned_by (FK User, related_name='+'), assigned_at, scheduled_at (null)
  unique (application, interviewer); trigger: interviewer must have role interviewer

pipeline.ApplicationEvent (append-only, enforced by triggers)
  application (FK, related_name='events'), event_type, actor (FK User, related_name='+'),
  from_stage (null), to_stage (null), body, recommendation, created_at
  event_type: created | stage_changed | rejected | reinstated | assigned | feedback_added

pipeline.AlertDismissal
  application (FK, related_name='dismissals'), stage_entered_at,
  dismissed_by (FK User, related_name='+'), dismissed_at
  unique (application, stage_entered_at)

All foreign keys use on_delete=PROTECT. Nothing is ever deleted.

Answer each of these, in your own words.

- Table by table: what columns and types does each one have?
- Which relationships are one-to-many, and which are many-to-many?
- Which constraints are enforced by the database, and which by application code — and why did you draw the line there?
- What did you deliberately denormalise?
- What would break first if this had 100x the data?
