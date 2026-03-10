from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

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
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def test_create_resume_and_export(client: TestClient) -> None:
    highlight_response = client.post("/highlights", json={"text": "Improved deployment speed by 40%."})
    assert highlight_response.status_code == 201
    highlight_id = highlight_response.json()["id"]

    payload = {
        "title": "Senior Software Engineer Resume",
        "contact_info": {
            "name": "Jordan Candidate",
            "email": "jordan@example.com",
            "phone": "555-0100",
            "location": "Remote",
            "linkedin": "https://linkedin.com/in/jordan",
            "website": "https://jordancandidate.dev",
        },
        "summary": "Backend-focused engineer with API and data modeling expertise.",
        "education": [
            {
                "school": "State University",
                "degree": "B.S. Computer Science",
                "field_of_study": "Computer Science",
                "start_date": "2015",
                "end_date": "2019",
                "location": "NYC",
                "details": "Graduated magna cum laude",
            }
        ],
        "experiences": [
            {
                "job_title": "Senior Engineer",
                "employer": "Acme Corp",
                "location": "Remote",
                "start_date": "2022-01",
                "end_date": None,
                "is_current": True,
                "description": "Led platform modernization.",
                "highlights": [
                    {"id": highlight_id},
                    {"text": "Designed an event-driven architecture for resume processing."},
                ],
            }
        ],
    }

    create_response = client.post("/resumes", json=payload)
    assert create_response.status_code == 201
    created = create_response.json()
    resume_id = created["id"]
    assert created["experiences"][0]["highlights"][0]["id"] == highlight_id

    export_response = client.get(f"/resumes/{resume_id}/export")
    assert export_response.status_code == 200
    exported = export_response.json()
    assert exported["schema_version"] == "1.0"
    assert exported["resume"]["title"] == payload["title"]
    assert len(exported["resume"]["experiences"][0]["highlights"]) == 2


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

