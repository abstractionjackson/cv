import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app import models, summary_generation
from app.database import Base, get_db
from app.main import app


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    db_file = tmp_path / "test_cv.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    testing_session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = testing_session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.state._testing_session_local = testing_session_local
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    if hasattr(app.state, "_testing_session_local"):
        delattr(app.state, "_testing_session_local")
    Base.metadata.drop_all(bind=engine)


def test_create_resume_and_export(client: TestClient) -> None:
    payload = {
        "title": "Senior Software Engineer Resume",
        "contact_info": {
            "name": "Jordan Candidate",
            "email": "jordan@example.com",
            "phone": "555-0100",
            "location": "Remote",
            "website": "https://jordancandidate.dev",
        },
        "summary": "Backend-focused engineer with API and data modeling expertise.",
        "education": [
            {
                "school": "State University",
                "degree": "B.S. Computer Science",
                "field_of_study": "Computer Science",
                "start_date": "2015-09-01",
                "end_date": "2019-05-15",
                "location": "NYC",
                "details": "Graduated magna cum laude",
            }
        ],
        "experiences": [
            {
                "job_title": "Senior Engineer",
                "employer": "Acme Corp",
                "location": "Remote",
                "start_date": "2022-01-02",
                "end_date": None,
                "is_current": True,
                "description": "Led platform modernization.",
                "highlights": [
                    {"text": "Improved deployment speed by 40%."},
                    {"text": "Designed an event-driven architecture for resume processing."},
                ],
            }
        ],
    }

    create_response = client.post("/resumes", json=payload)
    assert create_response.status_code == 201
    created = create_response.json()
    resume_id = created["id"]
    experience = created["experiences"][0]
    assert len(experience["highlights"]) == 2
    assert {entry["text"] for entry in experience["highlights"]} == {
        "Improved deployment speed by 40%.",
        "Designed an event-driven architecture for resume processing.",
    }
    for highlight in experience["highlights"]:
        assert highlight["experience_id"] == experience["id"]

    export_response = client.get(f"/resumes/{resume_id}/export")
    assert export_response.status_code == 200
    exported = export_response.json()
    assert exported["schema_version"] == "1.0"
    assert exported["resume"]["title"] == payload["title"]
    assert len(exported["resume"]["experiences"][0]["highlights"]) == 2

    document_response = client.get(f"/resumes/{resume_id}/document")
    assert document_response.status_code == 200
    assert "Senior Software Engineer Resume" in document_response.text
    assert "Jordan Candidate" in document_response.text
    assert "Acme Corp" in document_response.text
    assert "Jan. 2nd, 2022 — Present" in document_response.text
    assert "Sep. 1st, 2015 — May 15th, 2019" in document_response.text

    pdf_response = client.get(f"/resumes/{resume_id}/pdf")
    assert pdf_response.status_code == 200
    assert pdf_response.headers["content-type"] == "application/pdf"
    assert pdf_response.headers["content-disposition"] == f'inline; filename="resume-{resume_id}.pdf"'
    assert pdf_response.content.startswith(b"%PDF")


def test_create_resume_with_multiple_websites(client: TestClient) -> None:
    payload = {
        "title": "Multi Website Resume",
        "contact_info": {
            "name": "Web User",
            "email": "web@example.com",
            "websites": ["https://web1.example.com", "https://web2.example.com"],
        },
        "summary": None,
        "education": [],
        "experiences": [],
    }

    response = client.post("/resumes", json=payload)
    assert response.status_code == 201
    created = response.json()
    assert created["contact_info"]["websites"] == payload["contact_info"]["websites"]
    assert created["contact_info"]["website"] == payload["contact_info"]["websites"][0]

    resume_list = client.get("/resumes").json()
    resume = next(item for item in resume_list if item["id"] == created["id"])
    assert resume["contact_info"]["websites"] == payload["contact_info"]["websites"]


def test_resume_websites_are_deduplicated(client: TestClient) -> None:
    payload = {
        "title": "Dedup Websites",
        "contact_info": {
            "name": "Dedup User",
            "email": "dedup@example.com",
            "websites": [
                "https://duplicate.example.com",
                "https://duplicate.example.com",
                "https://unique.example.com",
            ],
        },
        "summary": None,
        "education": [],
        "experiences": [],
    }

    response = client.post("/resumes", json=payload)
    assert response.status_code == 201
    resume_id = response.json()["id"]

    export = client.get(f"/resumes/{resume_id}/export").json()
    contact_info = export["resume"]["contact_info"]
    assert contact_info["websites"] == ["https://duplicate.example.com", "https://unique.example.com"]
    assert len(contact_info["websites"]) == len(set(contact_info["websites"]))
def test_create_resume_with_unknown_highlight_returns_400(client: TestClient) -> None:
    payload = {
        "title": "Test Resume",
        "contact_info": {"name": "A", "email": "a@example.com"},
        "summary": None,
        "education": [],
        "experiences": [
            {
                "job_title": "Engineer",
                "employer": "Example",
                "highlights": [{"id": 9999}],
            }
        ],
    }
    response = client.post("/resumes", json=payload)
    assert response.status_code == 400
    assert "does not exist" in response.json()["detail"]


def test_generate_summary_returns_generated_text(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, str] = {}

    def fake_generate_summary(resume):
        captured["title"] = resume.title
        return "Platform engineer with deep experience in modernization and delivery."

    monkeypatch.setattr(summary_generation, "generate_summary", fake_generate_summary)

    payload = {
        "resume": {
            "title": "Summary Target Resume",
            "contact_info": {"name": "A", "email": "a@example.com"},
            "summary": None,
            "education": [],
            "experiences": [
                {
                    "job_title": "Engineer",
                    "employer": "Example Co",
                    "description": "Modernized backend services.",
                    "highlights": [{"text": "Improved release cadence across teams."}],
                }
            ],
        }
    }

    response = client.post("/summaries/generate", json=payload)

    assert response.status_code == 200
    assert response.json() == {
        "summary": "Platform engineer with deep experience in modernization and delivery."
    }
    assert captured["title"] == "Summary Target Resume"


def test_generate_summary_requires_experience_content(client: TestClient) -> None:
    payload = {
        "resume": {
            "title": "Empty Experience Resume",
            "contact_info": {"name": "A", "email": "a@example.com"},
            "summary": None,
            "education": [],
            "experiences": [{"job_title": "Engineer", "employer": "Example Co", "highlights": []}],
        }
    }

    response = client.post("/summaries/generate", json=payload)

    assert response.status_code == 400
    assert "At least one experience description or highlight is required" in response.json()["detail"]


def test_generate_summary_provider_failure_returns_503(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_generate_summary(_resume):
        raise summary_generation.SummaryGenerationError("Could not reach Ollama.")

    monkeypatch.setattr(summary_generation, "generate_summary", fake_generate_summary)

    payload = {
        "resume": {
            "title": "Unavailable Provider Resume",
            "contact_info": {"name": "A", "email": "a@example.com"},
            "summary": None,
            "education": [],
            "experiences": [
                {
                    "job_title": "Engineer",
                    "employer": "Example Co",
                    "description": "Built services.",
                    "highlights": [],
                }
            ],
        }
    }

    response = client.post("/summaries/generate", json=payload)

    assert response.status_code == 503
    assert response.json()["detail"] == "Could not reach Ollama."


def test_create_highlight_rejects_blank_text(client: TestClient) -> None:
    payload = {
        "title": "Highlight Parent Resume",
        "contact_info": {"name": "Blank Tester", "email": "blank@example.com"},
        "summary": None,
        "education": [],
        "experiences": [
            {
                "job_title": "Highlight Tester",
                "employer": "Highlight Labs",
                "highlights": [{"text": "Baseline highlight"}],
            }
        ],
    }
    response = client.post("/resumes", json=payload)
    assert response.status_code == 201
    resume_id = response.json()["id"]
    session_factory = app.state._testing_session_local
    with session_factory() as db:
        experience_id = db.scalar(
            select(models.Experience.id).where(models.Experience.resume_id == resume_id)
        )
    assert experience_id is not None
    highlight_response = client.post("/highlights", json={"text": "   ", "experience_id": experience_id})
    assert highlight_response.status_code == 400
    assert highlight_response.json()["detail"] == "Highlight text is required."


def test_ui_home_and_document_pages_render(client: TestClient) -> None:
    home = client.get("/")
    assert home.status_code == 200
    assert 'alt="CV Workspace logo"' in home.text
    assert 'href="/ui/resumes"' in home.text

    document = client.get("/document")
    assert document.status_code == 200
    assert "Document View" in document.text


def test_ui_resume_form_submission_creates_resume(client: TestClient) -> None:
    payload = {
        "title": "UI Resume",
        "contact_info": {
            "name": "UI User",
            "email": "ui@example.com",
            "phone": "",
            "location": "Remote",
            "website": "",
        },
        "summary": "Created from htmx form payload.",
        "education": [
            {
                "school": "Web University",
                "degree": "B.S. UI Engineering",
                "field_of_study": "Frontend Systems",
                "start_date": "2016",
                "end_date": "2020",
                "location": "Remote",
                "details": "",
            }
        ],
        "experiences": [
            {
                "job_title": "Frontend Engineer",
                "employer": "Browser Co",
                "location": "Remote",
                "start_date": "2021-01-03",
                "end_date": "",
                "is_current": True,
                "description": "Built component systems.",
                "highlights": [{"text": "Built reusable web components with htmx workflows."}],
            }
        ],
    }

    response = client.post("/ui/resumes", data={"payload": json.dumps(payload)})
    assert response.status_code == 200
    assert "UI Resume" in response.text
    assert "PDF" in response.text

    resumes_response = client.get("/resumes")
    assert resumes_response.status_code == 200
    resumes = resumes_response.json()
    assert any(item["title"] == "UI Resume" for item in resumes)

    # Find resume id
    resume_id = next(item["id"] for item in resumes if item["title"] == "UI Resume")

    # Test edit UI route
    edit_response = client.get(f"/ui/resume/{resume_id}/edit")
    assert edit_response.status_code == 200
    assert "UI Resume" in edit_response.text
    assert "Save Resume" in edit_response.text
    assert "Add summary" in edit_response.text
    assert "Created from htmx form payload." in edit_response.text
    assert 'data-role="summary-modal"' in edit_response.text
    assert 'data-role="highlight-modal"' in edit_response.text
    assert 'data-role="highlight-create-result"' in edit_response.text

    resume_list_response = client.get("/ui/resumes")
    assert resume_list_response.status_code == 200
    assert f'/resumes/{resume_id}/pdf' in resume_list_response.text
    assert '<button type="button" class="icon-button resume-card-action-button">' not in resume_list_response.text
    assert "Jan. 3rd, 2021 — Present" in resume_list_response.text

    # Test delete UI route
    delete_response = client.post(f"/ui/resume/{resume_id}/delete")
    assert delete_response.status_code == 200
    assert "UI Resume" not in delete_response.text
    resumes_response_after = client.get("/resumes")
    assert resumes_response_after.status_code == 200
    assert not any(item["id"] == resume_id for item in resumes_response_after.json())


def test_import_resume_json_file(client: TestClient) -> None:
    payload = {
        "title": "Import Source Resume",
        "contact_info": {"name": "Import User", "email": "import@example.com"},
        "summary": "Resume used for import testing.",
        "education": [],
        "experiences": [
            {
                "job_title": "Importer",
                "employer": "Import Labs",
                "highlights": [{"text": "Ensured JSON compatibility."}],
            }
        ],
    }

    create_response = client.post("/resumes", json=payload)
    assert create_response.status_code == 201
    resume_id = create_response.json()["id"]
    export_response = client.get(f"/resumes/{resume_id}/export")
    exported = export_response.json()

    import_response = client.post(
        "/ui/resumes/import",
        files={
            "resume_file": ("resume.json", json.dumps(exported).encode("utf-8"), "application/json"),
        },
    )
    assert import_response.status_code == 200
    assert payload["title"] in import_response.text

    resumes_response = client.get("/resumes")
    assert resumes_response.status_code == 200
    assert len(resumes_response.json()) == 2


def test_import_resume_invalid_json_shows_error(client: TestClient) -> None:
    response = client.post(
        "/ui/resumes/import",
        files={"resume_file": ("resume.json", b"not-json", "application/json")},
    )
    assert response.status_code == 200
    assert "Uploaded file is not valid JSON." in response.text
    resumes = client.get("/resumes").json()
    assert resumes == []


def test_directory_dashboard_and_experience_crud(client: TestClient) -> None:
    response = client.get("/ui/directory")
    assert response.status_code == 200
    assert "Directory" in response.text

    create_response = client.post("/ui/contacts/names/create", data={"value": "Directory Name"})
    assert create_response.status_code == 200
    assert "Directory Name" in create_response.text

    session_factory = app.state._testing_session_local
    with session_factory() as db:
        name_record = db.scalar(select(models.ContactName).where(models.ContactName.value == "Directory Name"))
        assert name_record is not None
        name_id = name_record.id

    update_response = client.post(
        f"/ui/contacts/names/{name_id}/update",
        data={"value": "Directory Renamed"},
    )
    assert update_response.status_code == 200
    assert "Directory Renamed" in update_response.text

    delete_response = client.post(f"/ui/contacts/names/{name_id}/delete")
    assert delete_response.status_code == 200
    with session_factory() as db:
        assert db.get(models.ContactName, name_id) is None

    client.post("/ui/contacts/names/create", data={"value": "Locked Name"})
    with session_factory() as db:
        locked_record = db.scalar(select(models.ContactName).where(models.ContactName.value == "Locked Name"))
        assert locked_record is not None
        locked_id = locked_record.id

    resume_payload = {
        "title": "Directory Uses Locked Name",
        "contact_info": {
            "name": "Locked Name",
            "email": "locked@example.com",
            "phone": "",
            "location": "",
            "website": "",
        },
        "summary": None,
        "education": [],
        "experiences": [],
    }
    resume_create = client.post("/resumes", json=resume_payload)
    assert resume_create.status_code == 201

    locked_delete = client.post(f"/ui/contacts/names/{locked_id}/delete")
    assert locked_delete.status_code == 400
    assert "Cannot delete" in locked_delete.text

    resume_payload_experience = {
        "title": "Directory Experience Resume",
        "contact_info": {
            "name": "Dir Experience Name",
            "email": "dir-exp@example.com",
            "phone": "",
            "location": "",
            "website": "",
        },
        "summary": None,
        "education": [],
        "experiences": [
            {
                "job_title": "Founder and Lead Engineer",
                "employer": "Golden Gate Software Solutions",
                "description": "",
                "highlights": [],
            }
        ],
    }
    experience_resume = client.post("/resumes", json=resume_payload_experience)
    assert experience_resume.status_code == 201

    with session_factory() as db:
        directory_experience = db.scalar(
            select(models.Experience).where(models.Experience.job_title == "Founder and Lead Engineer")
        )
        assert directory_experience is not None
        directory_experience_id = directory_experience.id

    job_title_original = "Founder and Lead Engineer"
    job_title_new = "Principal Engineer"
    rename_job_title = client.post(
        "/ui/directory/experience/job_titles/update",
        data={"original": job_title_original, "value": job_title_new},
    )
    assert rename_job_title.status_code == 200
    with session_factory() as db:
        assert db.scalar(select(models.Experience).where(models.Experience.job_title == job_title_new))
    client.post(
        "/ui/directory/experience/job_titles/update",
        data={"original": job_title_new, "value": job_title_original},
    )

    employer_original = "Golden Gate Software Solutions"
    employer_new = "Golden Gate Labs"
    rename_employer = client.post(
        "/ui/directory/experience/employers/update",
        data={"original": employer_original, "value": employer_new},
    )
    assert rename_employer.status_code == 200
    with session_factory() as db:
        assert db.scalar(select(models.Experience).where(models.Experience.employer == employer_new))
    client.post(
        "/ui/directory/experience/employers/update",
        data={"original": employer_new, "value": employer_original},
    )

    highlight_add = client.post(
        "/ui/directory/experience/highlights/create",
        data={"value": "Directory Highlight", "experience_id": str(directory_experience_id)},
    )
    assert highlight_add.status_code == 200
    with session_factory() as db:
        highlight = db.scalar(select(models.Highlight).where(models.Highlight.text == "Directory Highlight"))
        assert highlight is not None
        highlight_id = highlight.id

    highlight_update = client.post(
        f"/ui/directory/experience/highlights/{highlight_id}/update",
        data={"value": "Directory Highlight Updated"},
    )
    assert highlight_update.status_code == 200
    highlight_delete = client.post(f"/ui/directory/experience/highlights/{highlight_id}/delete")
    assert highlight_delete.status_code == 200
    with session_factory() as db:
        assert db.get(models.Highlight, highlight_id) is None

    resume_payload_with_highlight = {
        "title": "Directory Highlight Resume",
        "contact_info": {
            "name": "Locked Name",
            "email": "locked@example.com",
            "phone": "",
            "location": "",
            "website": "",
        },
        "summary": None,
        "education": [],
        "experiences": [
            {
                "job_title": "Engineer",
                "employer": "Company",
                "highlights": [{"text": "Locked Directory Highlight"}],
            }
        ],
    }
    resume_with_highlight = client.post("/resumes", json=resume_payload_with_highlight)
    assert resume_with_highlight.status_code == 201
    with session_factory() as db:
        locked_highlight = db.scalar(
            select(models.Highlight).where(models.Highlight.text == "Locked Directory Highlight")
        )
        assert locked_highlight is not None
        locked_highlight_id = locked_highlight.id
    locked_highlight_locked_delete = client.post(
        f"/ui/directory/experience/highlights/{locked_highlight_id}/delete"
    )
    assert locked_highlight_locked_delete.status_code == 400


def test_ui_highlight_create_partial_returns_payload(client: TestClient) -> None:
    resume_payload = {
        "title": "Modal Highlight Resume",
        "contact_info": {"name": "Modal Tester", "email": "modal@example.com"},
        "summary": None,
        "education": [],
        "experiences": [
            {
                "job_title": "Modal Tester",
                "employer": "Modal Employer",
                "start_date": "2023-01-01",
                "end_date": None,
                "highlights": [],
            }
        ],
    }
    resume_response = client.post("/resumes", json=resume_payload)
    assert resume_response.status_code == 201
    resume_id = resume_response.json()["id"]
    session_factory = app.state._testing_session_local
    with session_factory() as db:
        experience_id = db.scalar(
            select(models.Experience.id).where(models.Experience.resume_id == resume_id)
        )
    assert experience_id is not None
    response = client.post(
        "/ui/highlights/create",
        data={"value": "Modal Created Highlight", "experience_id": experience_id},
    )
    assert response.status_code == 200
    assert 'data-role="highlight-create-payload"' in response.text
    assert 'data-status="success"' in response.text
    assert 'data-highlight-text="Modal Created Highlight"' in response.text

    session_factory = app.state._testing_session_local
    with session_factory() as db:
        highlight = db.scalar(select(models.Highlight).where(models.Highlight.text == "Modal Created Highlight"))
        assert highlight is not None


def test_ui_create_resume_persists_new_contact_values(client: TestClient) -> None:
    """Regression: new email/location/website entered via the contact modal must
    be stored as directory records when the resume form is submitted."""
    payload = {
        "title": "Contact Persistence Test",
        "contact_info": {
            "name": "New Name Via Modal",
            "email": "new-modal@example.com",
            "phone": "555-9999",
            "location": "New Location Via Modal",
            "website": "https://new-website.example.com",
        },
        "summary": None,
        "education": [],
        "experiences": [],
    }

    response = client.post("/ui/resumes", data={"payload": json.dumps(payload)})
    assert response.status_code == 200, response.text

    session_factory = app.state._testing_session_local
    with session_factory() as db:
        assert db.scalar(select(models.ContactName).where(models.ContactName.value == "New Name Via Modal"))
        assert db.scalar(select(models.ContactEmail).where(models.ContactEmail.value == "new-modal@example.com"))
        assert db.scalar(select(models.ContactPhone).where(models.ContactPhone.value == "555-9999"))
        assert db.scalar(select(models.ContactLocation).where(models.ContactLocation.value == "New Location Via Modal"))
        assert db.scalar(select(models.ContactWebsite).where(models.ContactWebsite.value == "https://new-website.example.com"))
