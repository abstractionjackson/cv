# cv

`cv` is a FastAPI backend for managing professional resumes. It stores data in SQLite and supports JSON export that is validated against JSON Schema.

## Features

- Resume CRUD with nested sections:
  - Contact info
  - Optional summary
  - Education
  - Experience
- Reusable highlight bullets that can be attached to experiences
- Resume export endpoint validated using JSON Schema

## Quickstart

1. Create a virtual environment and install dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

2. Run the API:

```bash
uvicorn app.main:app --reload
```

3. Open docs:

```text
http://127.0.0.1:8000/docs
```

## Key Endpoints

- `POST /highlights` create or reuse a highlight
- `GET /highlights` list highlights
- `POST /resumes` create a resume
- `GET /resumes` list resumes
- `GET /resumes/{resume_id}` fetch a resume
- `PUT /resumes/{resume_id}` replace a resume
- `DELETE /resumes/{resume_id}` delete a resume
- `GET /resumes/{resume_id}/export` get schema-validated JSON export
- `GET /schemas/resume-export` get the JSON schema used for exports

## Example: Create Resume

```bash
curl -X POST http://127.0.0.1:8000/resumes \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Senior Backend Engineer",
    "contact_info": {
      "name": "Jordan Candidate",
      "email": "jordan@example.com",
      "phone": "555-0100",
      "location": "Remote"
    },
    "summary": "Backend engineer with strong API design experience.",
    "education": [],
    "experiences": [
      {
        "job_title": "Senior Engineer",
        "employer": "Acme Corp",
        "is_current": true,
        "highlights": [
          {"text": "Improved deployment speed by 40%."}
        ]
      }
    ]
  }'
```

