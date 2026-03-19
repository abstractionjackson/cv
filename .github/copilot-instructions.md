# Copilot Instructions

## Project Overview

FastAPI application for managing professional resumes. Includes a JSON REST API with SQLite persistence and a desktop-focused web UI (Jinja2 templates + HTMX + Web Components + Pico CSS).

## Commands

```bash
# Setup
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# Run dev server
uvicorn app.main:app --reload

# Run all tests
pytest

# Run a single test
pytest tests/test_api.py::test_create_resume_and_export -v
```

Database location is controlled by `CV_DATABASE_URL` env var (defaults to `sqlite:///./cv.db`).

## Architecture

The app is split into two route layers, both defined in `main.py`:
- **API routes** (`/resumes`, `/highlights`, `/schemas`) — return JSON, used by the frontend's form submission
- **UI routes** (`/ui/*`, defined in `ui.py`) — return HTML partials consumed by HTMX

```
app/
├── main.py          # App setup, lifespan (DB init + migration), API routes
├── ui.py            # HTMX HTML-returning routes
├── crud.py          # All DB operations
├── models.py        # SQLAlchemy ORM models
├── schemas.py       # Pydantic request/response models
├── resume_export.py # JSON Schema-validated export logic
└── database.py      # Engine, session factory, get_db dependency
```

Templates live in `templates/`, static assets in `static/`. The main JS file is `static/app.js`.

## Key Conventions

### Data Model
- Contact fields (`contact_names`, `contact_emails`, etc.) are normalized into separate tables and reused across resumes — never duplicated inline.
- `crud.py` uses a **get-or-create** pattern for all reusable contact fields.
- `ExperienceHighlight` is a join table with a `display_order` field; use it for ordering highlight bullets on an experience.
- Cascading deletes are set on owned records (education, experience); highlights use `RESTRICT` to prevent deletion if referenced.

### Schemas
- `HighlightRef` in `schemas.py` accepts either an `id` (existing highlight) or `text` (new highlight) — a model validator enforces exactly one must be set.
- Use `ResumeWrite` for creation/update inputs, `ResumeRead` for API responses, and `ResumeExport` for the validated JSON export.

### CRUD / ORM
- Load nested relationships with `selectinload` (not lazy loading) — see `crud.py` for examples.
- The `to_resume_read()` helper in `crud.py` transforms ORM objects into `ResumeRead` Pydantic instances.

### UI / HTMX
- UI routes return HTML partials. Use `HX-Trigger` response headers to signal state changes to other components (e.g., after creating a resume, trigger a list refresh).
- `templates/partials/` holds all HTMX-swappable fragments.
- The `ResumeComposer` custom element in `static/app.js` manages the resume creation form: it reads reusable data from JSON `<script>` tags rendered by the server, serializes form state to JSON, and posts it to the API.

### API Responses
- `201 Created` for POST, `204 No Content` for DELETE, `400` for validation errors, `404` for not found.
- Export endpoint (`GET /resumes/{id}/export`) validates the output against a JSON Schema before returning.
