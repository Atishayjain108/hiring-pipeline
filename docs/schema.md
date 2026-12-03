# Schema

## Table-by-table breakdown

```mermaid
erDiagram
    User ||--o{ JobOpening : creates
    JobOpening ||--o{ Application : receives
    Application ||--o{ InterviewAssignment : has
    User ||--o{ InterviewAssignment : "assigned as interviewer"
    Application ||--o{ ApplicationEvent : logs
    User ||--o{ ApplicationEvent : triggers
    Application ||--o{ AlertDismissal : suppresses
```

- **`accounts_user` (`accounts.User`, extends `AbstractUser`):**
  - `id` (bigint PK), `username` (varchar, stores lower-cased email), `email` (varchar), `password` (hashed), `role` (varchar: `recruiter` | `interviewer`, default `interviewer`), plus standard Django auth fields.
- **`pipeline_jobopening` (`pipeline.JobOpening`):**
  - `id` (bigint PK), `title` (varchar), `department` (varchar), `description` (text), `status` (varchar: `open` | `closed`), `archived_at` (timestamptz, nullable), `created_by_id` (FK -> `accounts_user`, `PROTECT`), `created_at` (timestamptz), `updated_at` (timestamptz).
- **`pipeline_application` (`pipeline.Application`):**
  - `id` (bigint PK), `job_opening_id` (FK -> `pipeline_jobopening`, `PROTECT`), `candidate_name` (varchar), `email` (varchar, normalised lowercase in `save()`), `source` (varchar: `linkedin` | `referral` | `careers_page` | `agency` | `other`), `notes` (text), `stage` (varchar: `applied` | `screening` | `interview` | `offer` | `hired` | `rejected`), `rejected_from_stage` (varchar, nullable), `stage_entered_at` (timestamptz), `created_by_id` (FK -> `accounts_user`, `PROTECT`), `created_at` (timestamptz), `updated_at` (timestamptz).
- **`pipeline_interviewassignment` (`pipeline.InterviewAssignment`):**
  - `id` (bigint PK), `application_id` (FK -> `pipeline_application`, `PROTECT`), `interviewer_id` (FK -> `accounts_user`, `PROTECT`), `assigned_by_id` (FK -> `accounts_user`, `PROTECT`), `assigned_at` (timestamptz), `scheduled_at` (timestamptz, nullable).
- **`pipeline_applicationevent` (`pipeline.ApplicationEvent`):**
  - `id` (bigint PK), `application_id` (FK -> `pipeline_application`, `PROTECT`), `event_type` (varchar: `created` | `stage_changed` | `rejected` | `reinstated` | `assigned` | `feedback_added`), `actor_id` (FK -> `accounts_user`, `PROTECT`), `from_stage` (varchar, nullable), `to_stage` (varchar, nullable), `body` (text), `recommendation` (varchar), `created_at` (timestamptz).
- **`pipeline_alertdismissal` (`pipeline.AlertDismissal`):**
  - `id` (bigint PK), `application_id` (FK -> `pipeline_application`, `PROTECT`), `stage_entered_at` (timestamptz), `dismissed_by_id` (FK -> `accounts_user`, `PROTECT`), `dismissed_at` (timestamptz).

*(No model uses `auto_now` or `auto_now_add`; timestamps are passed explicitly via `now` so tests and `seed_demo` can control time.)*

## Relationships

- **One-to-many:** `JobOpening` -> `Application`; `Application` -> `ApplicationEvent`; `Application` -> `AlertDismissal`; `User` -> `JobOpening` / `Application` / `ApplicationEvent`.
- **Many-to-many:** `Application` <-> `User` (interviewers) via `InterviewAssignment`.

## Database vs. application enforcement (and where I drew the line)

My rule was: **invariants about what data can exist belong in PostgreSQL; rules about who can act and in what sequence belong in Python.**

- **Enforced by PostgreSQL:**
  - `on_delete=PROTECT` on every foreign key (no accidental cascade deletes).
  - `CheckConstraint` (`rejected_from_stage_matches_stage`): `stage = 'rejected'` iff `rejected_from_stage IS NOT NULL`.
  - Conditional `UniqueConstraint` (`one_active_application_per_email_per_opening`): unique `(Lower('email'), 'job_opening')` where `stage != 'rejected'`, preventing duplicate active applications while allowing reapplication after rejection.
  - Unique constraints on `(application, interviewer)` and `(application, stage_entered_at)`.
  - PL/pgSQL triggers in `0002_events_append_only.py`: `BEFORE UPDATE OR DELETE` and `BEFORE TRUNCATE` on `pipeline_applicationevent` raise an exception; `BEFORE INSERT OR UPDATE` on `pipeline_interviewassignment` rejects any user whose `role != 'interviewer'`.
- **Enforced by application code:**
  - Stage progression order (`rules.decide()`), role permissions (`@require_role`), row visibility (`visible_applications`), archived read-only checks, and the strict `> 10 days` stall threshold.

## What I deliberately denormalised

`Application.stage`, `rejected_from_stage`, and `stage_entered_at` are projections of the `ApplicationEvent` log. Storing them directly on `Application` keeps list filtering, pipeline-order sorting, dashboard counts, and stalled-alert queries fast without replaying events on every request. To prevent drift, `services.transition()` is the only code allowed to update those fields, and it writes both the `Application` row and the `ApplicationEvent` row inside the same `transaction.atomic()` block while holding a `select_for_update()` lock.

## What would break first at 100x the data?

1. **Offset pagination and `COUNT(*)`** on `/applications/` will degrade on deep pages -> switch to keyset pagination.
2. **`icontains` search** on `candidate_name` and `email` does a sequential scan -> add PostgreSQL `pg_trgm` GIN indexes.
3. **Navbar alert badge query** runs on every recruiter page load -> cache per recruiter or maintain a lightweight counter.
4. **`pipeline_applicationevent` table growth** -> partition the table by month on `created_at`.
