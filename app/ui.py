from __future__ import annotations

import json
from typing import Annotated, Any, Optional

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile, status
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from jsonschema import ValidationError as JSONSchemaValidationError
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import crud, models, resume_export, schemas
from app.database import get_db
from app.presentation import format_date_range, format_display_date

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory="templates")
templates.env.globals["format_date_range"] = format_date_range
templates.env.filters["format_display_date"] = format_display_date


def _collect_reusable_sections(db: Session) -> dict[str, list[dict[str, Any]]]:
    resumes = [crud.to_resume_read(item) for item in crud.list_resumes(db)]
    highlight_items = crud.list_highlights(db)

    contact_names = list(db.scalars(select(models.ContactName).order_by(models.ContactName.value)))
    contact_emails = list(db.scalars(select(models.ContactEmail).order_by(models.ContactEmail.value)))
    contact_phones = list(db.scalars(select(models.ContactPhone).order_by(models.ContactPhone.value)))
    contact_locations = list(
        db.scalars(select(models.ContactLocation).order_by(models.ContactLocation.value))
    )
    contact_websites = list(
        db.scalars(select(models.ContactWebsite).order_by(models.ContactWebsite.value))
    )

    educations: dict[tuple[str, str, str, str, str, str, str], dict[str, Any]] = {}
    experiences: dict[tuple[Any, ...], dict[str, Any]] = {}
    highlights: dict[str, dict[str, Any]] = {}
    for item in highlight_items:
        highlights.setdefault(
            item.text,
            {
                "id": item.id,
                "text": item.text,
                "experience_id": item.experience_id,
            },
        )

    for resume in resumes:
        for education in resume.education:
            education_key = (
                education.school,
                education.degree,
                education.field_of_study or "",
                education.start_date or "",
                education.end_date or "",
                education.location or "",
                education.details or "",
            )
            educations.setdefault(
                education_key,
                {
                    "school": education.school,
                    "degree": education.degree,
                    "field_of_study": education.field_of_study or "",
                    "start_date": education.start_date or "",
                    "end_date": education.end_date or "",
                    "location": education.location or "",
                    "details": education.details or "",
                },
            )

        for experience in resume.experiences:
            highlight_texts = tuple(item.text for item in experience.highlights)
            experience_key = (
                experience.job_title,
                experience.employer,
                experience.location or "",
                experience.start_date or "",
                experience.end_date or "",
                experience.is_current,
                experience.description or "",
                highlight_texts,
            )
            experiences.setdefault(
                experience_key,
                {
                    "job_title": experience.job_title,
                    "employer": experience.employer,
                    "location": experience.location or "",
                    "start_date": experience.start_date or "",
                    "end_date": experience.end_date or "",
                    "is_current": experience.is_current,
                    "description": experience.description or "",
                    "highlights": list(highlight_texts),
                },
            )
            for highlight in experience.highlights:
                highlights.setdefault(
                    highlight.text,
                    {
                        "id": highlight.id,
                        "text": highlight.text,
                        "experience_id": highlight.experience_id,
                    },
                )

    return {
        "contact_names": [{"id": item.id, "value": item.value} for item in contact_names],
        "contact_emails": [{"id": item.id, "value": item.value} for item in contact_emails],
        "contact_phones": [{"id": item.id, "value": item.value} for item in contact_phones if item.value],
        "contact_locations": [{"id": item.id, "value": item.value} for item in contact_locations if item.value],
        "contact_websites": [{"id": item.id, "value": item.value} for item in contact_websites if item.value],
        "educations": sorted(educations.values(), key=lambda item: (item["school"], item["degree"])),
        "experiences": sorted(experiences.values(), key=lambda item: (item["employer"], item["job_title"])),
        "highlights": sorted(highlights.values(), key=lambda item: item["text"].lower()),
    }


def _validation_error_message(exc: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}" for error in exc.errors()
    )


def _highlight_modal_response(
    request: Request,
    *,
    highlight: models.Highlight | None = None,
    error_message: str | None = None,
    status_code: int = status.HTTP_200_OK,
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "partials/highlight_modal_result.html",
        {
            "highlight": highlight,
            "error_message": error_message,
        },
        status_code=status_code,
    )


def _directory_response(
    request: Request,
    db: Session,
    *,
    error_message: str | None = None,
    status_message: str | None = None,
    status_code: int = status.HTTP_200_OK,
) -> HTMLResponse:
    contact_sections = crud.list_contact_directory_sections(db)
    experience_sections = crud.list_experience_directory_sections(db)
    return templates.TemplateResponse(
        request,
        "partials/contact_directory.html",
        {
            "contact_sections": contact_sections,
            "experience_sections": experience_sections,
            "error_message": error_message,
            "status_message": status_message,
        },
        status_code=status_code,
    )


@router.get("/", response_class=HTMLResponse)
def ui_home(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "index.html", {})


@router.get("/document", response_class=HTMLResponse)
def ui_document(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "document.html", {})


def _resume_list_response(
    request: Request,
    db: Session,
    *,
    error_message: str | None = None,
    status_code: int = status.HTTP_200_OK,
) -> HTMLResponse:
    resumes = [crud.to_resume_read(item) for item in crud.list_resumes(db)]
    return templates.TemplateResponse(
        request,
        "partials/resume_list.html",
        {
            "resumes": resumes,
            "error_message": error_message,
        },
        status_code=status_code,
    )


def _resume_write_from_export(export_payload: schemas.ResumeExport) -> schemas.ResumeWrite:
    resume = export_payload.resume
    return schemas.ResumeWrite(
        title=resume.title,
        contact_info=resume.contact_info,
        summary=resume.summary,
        education=[
            schemas.EducationBase(
                school=education.school,
                degree=education.degree,
                field_of_study=education.field_of_study,
                start_date=education.start_date,
                end_date=education.end_date,
                location=education.location,
                details=education.details,
            )
            for education in resume.education
        ],
        experiences=[
            schemas.ExperienceBase(
                job_title=experience.job_title,
                employer=experience.employer,
                location=experience.location,
                start_date=experience.start_date,
                end_date=experience.end_date,
                is_current=experience.is_current,
                description=experience.description,
                highlights=[
                    schemas.HighlightRef(text=highlight.text)
                    for highlight in experience.highlights
                ],
            )
            for experience in resume.experiences
        ],
)


@router.get("/ui/resumes", response_class=HTMLResponse)
def ui_resumes_list(request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
    return _resume_list_response(request, db)


@router.post("/ui/resumes/import", response_class=HTMLResponse)
def ui_resume_import(
    request: Request,
    resume_file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> HTMLResponse:
    error_message: str | None = None
    try:
        payload = json.loads(resume_file.file.read())
        export_payload = resume_export.validate_resume_export(payload)
        resume_write = _resume_write_from_export(export_payload)
        crud.create_resume(db, resume_write)
    except json.JSONDecodeError:
        error_message = "Uploaded file is not valid JSON."
    except JSONSchemaValidationError as exc:
        error_message = resume_export.validate_resume_export_error_message(exc)
    except ValidationError as exc:
        error_message = _validation_error_message(exc)
    except ValueError as exc:
        error_message = str(exc)
    return _resume_list_response(request, db, error_message=error_message)


@router.get("/ui/resume/new", response_class=HTMLResponse)
def ui_resume_new(request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
    reusable = _collect_reusable_sections(db)
    return templates.TemplateResponse(
        request,
        "partials/resume_form.html",
        {
            "error_message": None,
            "reusable_data": reusable,
            "initial_resume": None,
        },
    )


@router.get("/ui/directory", response_class=HTMLResponse)
def ui_directory(request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
    return _directory_response(request, db)


@router.get("/ui/contacts", response_class=HTMLResponse)
def ui_contact_directory_legacy(request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
    return _directory_response(request, db)


@router.post("/ui/contacts/{category}/create", response_class=HTMLResponse)
def ui_contact_directory_create(
    request: Request,
    category: str,
    value: Annotated[str, Form(...)],
    db: Session = Depends(get_db),
) -> HTMLResponse:
    status_message: str | None = None
    error_message: str | None = None
    status_code = status.HTTP_200_OK
    try:
        config = crud.get_contact_directory_config(category)
        record = crud.create_contact_directory_value(db, category, value)
        status_message = f"Added {record.value} to {config.title}."
    except ValueError as exc:
        error_message = str(exc)
        status_code = status.HTTP_400_BAD_REQUEST
    return _directory_response(
        request,
        db,
        error_message=error_message,
        status_message=status_message,
        status_code=status_code,
    )


@router.post("/ui/contacts/{category}/{item_id}/update", response_class=HTMLResponse)
def ui_contact_directory_update(
    request: Request,
    category: str,
    item_id: int,
    value: Annotated[str, Form(...)],
    db: Session = Depends(get_db),
) -> HTMLResponse:
    status_message: str | None = None
    error_message: str | None = None
    status_code = status.HTTP_200_OK
    try:
        config = crud.get_contact_directory_config(category)
        record = crud.update_contact_directory_value(db, category, item_id, value)
        status_message = f"Updated {config.single_label} to {record.value}."
    except ValueError as exc:
        error_message = str(exc)
        status_code = status.HTTP_400_BAD_REQUEST
    return _directory_response(
        request,
        db,
        error_message=error_message,
        status_message=status_message,
        status_code=status_code,
    )


@router.post("/ui/contacts/{category}/{item_id}/delete", response_class=HTMLResponse)
def ui_contact_directory_delete(
    request: Request,
    category: str,
    item_id: int,
    db: Session = Depends(get_db),
) -> HTMLResponse:
    status_message: str | None = None
    error_message: str | None = None
    status_code = status.HTTP_200_OK
    try:
        config = crud.get_contact_directory_config(category)
        crud.delete_contact_directory_value(db, category, item_id)
        status_message = f"Removed {config.single_label}."
    except ValueError as exc:
        error_message = str(exc)
        status_code = status.HTTP_400_BAD_REQUEST
    return _directory_response(
        request,
        db,
        error_message=error_message,
        status_message=status_message,
        status_code=status_code,
    )


@router.post("/ui/directory/experience/job_titles/update", response_class=HTMLResponse)
def ui_directory_job_title_update(
    request: Request,
    original: Annotated[str, Form(...)],
    value: Annotated[str, Form(...)],
    db: Session = Depends(get_db),
) -> HTMLResponse:
    status_message: str | None = None
    error_message: str | None = None
    status_code = status.HTTP_200_OK
    try:
        crud.rename_job_title(db, original, value)
        status_message = "Job title updated."
    except ValueError as exc:
        error_message = str(exc)
        status_code = status.HTTP_400_BAD_REQUEST
    return _directory_response(
        request,
        db,
        error_message=error_message,
        status_message=status_message,
        status_code=status_code,
    )


@router.post("/ui/directory/experience/employers/update", response_class=HTMLResponse)
def ui_directory_employer_update(
    request: Request,
    original: Annotated[str, Form(...)],
    value: Annotated[str, Form(...)],
    db: Session = Depends(get_db),
) -> HTMLResponse:
    status_message: str | None = None
    error_message: str | None = None
    status_code = status.HTTP_200_OK
    try:
        crud.rename_employer(db, original, value)
        status_message = "Employer updated."
    except ValueError as exc:
        error_message = str(exc)
        status_code = status.HTTP_400_BAD_REQUEST
    return _directory_response(
        request,
        db,
        error_message=error_message,
        status_message=status_message,
        status_code=status_code,
    )


@router.post("/ui/directory/experience/highlights/create", response_class=HTMLResponse)
def ui_directory_highlight_create(
    request: Request,
    value: Annotated[str, Form(...)],
    experience_id: Annotated[int | None, Form()] = None,
    db: Session = Depends(get_db),
) -> HTMLResponse:
    status_message: str | None = None
    error_message: str | None = None
    status_code = status.HTTP_200_OK
    try:
        crud.create_highlight(db, schemas.HighlightCreate(text=value), experience_id=experience_id)
        status_message = "Highlight added."
    except ValueError as exc:
        error_message = str(exc)
        status_code = status.HTTP_400_BAD_REQUEST
    return _directory_response(
        request,
        db,
        error_message=error_message,
        status_message=status_message,
        status_code=status_code,
    )


@router.post(
    "/ui/directory/experience/highlights/{highlight_id}/update",
    response_class=HTMLResponse,
)
def ui_directory_highlight_update(
    request: Request,
    highlight_id: int,
    value: Annotated[str, Form(...)],
    db: Session = Depends(get_db),
) -> HTMLResponse:
    status_message: str | None = None
    error_message: str | None = None
    status_code = status.HTTP_200_OK
    try:
        crud.update_highlight_value(db, highlight_id, value)
        status_message = "Highlight updated."
    except ValueError as exc:
        error_message = str(exc)
        status_code = status.HTTP_400_BAD_REQUEST
    return _directory_response(
        request,
        db,
        error_message=error_message,
        status_message=status_message,
        status_code=status_code,
    )


@router.post(
    "/ui/directory/experience/highlights/{highlight_id}/delete",
    response_class=HTMLResponse,
)
def ui_directory_highlight_delete(
    request: Request,
    highlight_id: int,
    db: Session = Depends(get_db),
) -> HTMLResponse:
    status_message: str | None = None
    error_message: str | None = None
    status_code = status.HTTP_200_OK
    try:
        crud.delete_highlight_value(db, highlight_id)
        status_message = "Highlight removed."
    except ValueError as exc:
        error_message = str(exc)
        status_code = status.HTTP_400_BAD_REQUEST
    return _directory_response(
        request,
        db,
        error_message=error_message,
        status_message=status_message,
        status_code=status_code,
    )


@router.post("/ui/highlights/create", response_class=HTMLResponse)
def ui_resume_highlight_create(
    request: Request,
    value: Annotated[str, Form(...)],
    experience_id: Annotated[int | None, Form()] = None,
    db: Session = Depends(get_db),
) -> HTMLResponse:
    try:
        highlight = crud.create_highlight(
            db, schemas.HighlightCreate(text=value), experience_id=experience_id
        )
    except ValueError as exc:
        return _highlight_modal_response(
            request,
            error_message=str(exc),
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return _highlight_modal_response(request, highlight=highlight)

@router.get("/ui/resume/{resume_id}/edit", response_class=HTMLResponse)
def ui_resume_edit(request: Request, resume_id: int, db: Session = Depends(get_db)) -> HTMLResponse:
    resume = crud.get_resume(db, resume_id)
    if not resume:
        return _resume_list_response(
            request,
            db,
            error_message="Resume not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    reusable = _collect_reusable_sections(db)
    initial_resume = crud.to_resume_read(resume).model_dump()
    # Convert datetime fields to strings for JSON serialization
    initial_resume = json.loads(json.dumps(initial_resume, default=str))
    return templates.TemplateResponse(
        request,
        "partials/resume_form.html",
        {
            "error_message": None,
            "reusable_data": reusable,
            "initial_resume": initial_resume,
        },
    )

@router.post("/ui/resume/{resume_id}/delete", response_class=HTMLResponse)
def ui_resume_delete(request: Request, resume_id: int, db: Session = Depends(get_db)) -> HTMLResponse:
    try:
        crud.delete_resume(db, resume_id)
    except Exception as exc:
        return _resume_list_response(
            request,
            db,
            error_message=f"Delete failed: {exc}",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return _resume_list_response(request, db)


@router.post("/ui/resumes", response_class=HTMLResponse)
def ui_create_resume(
    request: Request, payload: Annotated[str, Form(...)], db: Session = Depends(get_db)
) -> HTMLResponse:
    initial_resume: dict[str, Any] | None = None
    try:
        initial_resume = json.loads(payload)
        resume_write = schemas.ResumeWrite.model_validate(initial_resume)
        crud.create_resume(db, resume_write)
    except json.JSONDecodeError as exc:
        error_message = f"Invalid payload JSON: {exc.msg}."
    except ValidationError as exc:
        error_message = _validation_error_message(exc)
    except ValueError as exc:
        error_message = str(exc)
    else:
        response = _resume_list_response(request, db)
        response.headers["HX-Trigger"] = json.dumps({"resumeSaved": True})
        return response

    reusable = _collect_reusable_sections(db)
    return templates.TemplateResponse(
        request,
        "partials/resume_form.html",
        {
            "error_message": error_message,
            "reusable_data": reusable,
            "initial_resume": initial_resume,
        },
        status_code=status.HTTP_400_BAD_REQUEST,
    )

@router.post("/ui/resume/{resume_id}/update", response_class=HTMLResponse)
def ui_update_resume(
    request: Request, resume_id: int, payload: Annotated[str, Form(...)], db: Session = Depends(get_db)
) -> HTMLResponse:
    initial_resume: dict[str, Any] | None = None
    try:
        initial_resume = json.loads(payload)
        resume_write = schemas.ResumeWrite.model_validate(initial_resume)
        updated = crud.update_resume(db, resume_id, resume_write)
        if not updated:
            raise ValueError("Resume not found.")
    except json.JSONDecodeError as exc:
        error_message = f"Invalid payload JSON: {exc.msg}."
    except ValidationError as exc:
        error_message = _validation_error_message(exc)
    except ValueError as exc:
        error_message = str(exc)
    else:
        response = _resume_list_response(request, db)
        response.headers["HX-Trigger"] = json.dumps({"resumeUpdated": True})
        return response

    reusable = _collect_reusable_sections(db)
    return templates.TemplateResponse(
        request,
        "partials/resume_form.html",
        {
            "error_message": error_message,
            "reusable_data": reusable,
            "initial_resume": initial_resume,
        },
        status_code=status.HTTP_400_BAD_REQUEST,
    )
