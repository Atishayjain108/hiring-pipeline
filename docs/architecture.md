# Architecture

## What are the moving pieces, and how do they talk to each other?

I built this as a single server-rendered Django 5.2 application backed by PostgreSQL. Keeping the UI and business rules in one deployable unit means permissions, stage transitions, and data visibility are enforced in one place on the server—the browser only handles convenience (debounced search, Chart.js rendering, dark mode), never truth.

```mermaid
flowchart TD
    Browser["Browser (Django Templates + Tailwind + HTMX)"]
    Browser -->|"HTTPS + Session Cookie + CSRF Token"| URLs["config/urls.py"]
    URLs --> Views["pipeline/views.py<br/>(@require_role / @login_required)"]

    Views -->|"All Reads"| Selectors["pipeline/selectors.py<br/>(visible_applications choke point)"]
    Views -->|"All Writes"| Services["pipeline/services.py<br/>(transition / bulk_apply / dismiss_alert)"]
    Services -->|"Pure Validation"| Rules["pipeline/rules.py<br/>(decide - zero DB access)"]

    Selectors --> DB[("PostgreSQL<br/>Constraints, Row Locks, Append-Only Triggers")]
    Services --> DB
