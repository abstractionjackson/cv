from dataclasses import dataclass
from typing import Any, Optional, Type, TypeVar

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app import models, schemas

resume_load_options = (
    selectinload(models.Resume.contact_name),
    selectinload(models.Resume.contact_email),
    selectinload(models.Resume.contact_phone),
    selectinload(models.Resume.contact_location),
    selectinload(models.Resume.contact_website),
    selectinload(models.Resume.educations),
    selectinload(models.Resume.experiences)
    .selectinload(models.Experience.highlight_links)
    .selectinload(models.ExperienceHighlight.highlight),
    selectinload(models.Resume.website_links).selectinload(models.ResumeWebsite.website),
)


ContactFieldModel = TypeVar(
    "ContactFieldModel",
    models.ContactName,
    models.ContactEmail,
    models.ContactPhone,
    models.ContactLocation,
    models.ContactWebsite,
)


@dataclass(frozen=True)
class ContactDirectoryConfig:
    key: str
    title: str
    single_label: str
    description: str
    model: Type[ContactFieldModel]
    resume_column: Any
    field_label: str
    count_label: str


CONTACT_DIRECTORY_CONFIGS: dict[str, ContactDirectoryConfig] = {
    "names": ContactDirectoryConfig(
        key="names",
        title="Names",
        single_label="name",
        description="People or organization names reused across resumes.",
        model=models.ContactName,
        resume_column=models.Resume.contact_name_id,
        field_label="Contact name",
        count_label="Resumes",
    ),
    "emails": ContactDirectoryConfig(
        key="emails",
        title="Emails",
        single_label="email",
        description="Common email addresses available to every resume.",
        model=models.ContactEmail,
        resume_column=models.Resume.contact_email_id,
        field_label="Contact email",
        count_label="Resumes",
    ),
    "phones": ContactDirectoryConfig(
        key="phones",
        title="Phone Numbers",
        single_label="phone number",
        description="Optional phone numbers that can be shared.",
        model=models.ContactPhone,
        resume_column=models.Resume.contact_phone_id,
        field_label="Contact phone",
        count_label="Resumes",
    ),
    "locations": ContactDirectoryConfig(
        key="locations",
        title="Locations",
        single_label="location",
        description="Geographic tags such as cities or regions.",
        model=models.ContactLocation,
        resume_column=models.Resume.contact_location_id,
        field_label="Contact location",
        count_label="Resumes",
    ),
    "websites": ContactDirectoryConfig(
        key="websites",
        title="Websites",
        single_label="website",
        description="Portfolio or profile URLs.",
        model=models.ContactWebsite,
        resume_column=models.Resume.contact_website_id,
        field_label="Contact website",
        count_label="Resumes",
    ),
}


def _get_or_create_contact_value(
    db: Session,
    model: Type[ContactFieldModel],
    value: Optional[str],
    *,
    required: bool = False,
    field_label: str,
) -> Optional[ContactFieldModel]:
    cleaned = (value or "").strip()
    if not cleaned:
        if required:
            raise ValueError(f"{field_label} is required.")
        return None

    existing = db.scalar(select(model).where(model.value == cleaned))
    if existing:
        return existing

    record = model(value=cleaned)
    db.add(record)
    db.flush()
    return record


def _get_contact_directory_config(category: str) -> ContactDirectoryConfig:
    try:
        return CONTACT_DIRECTORY_CONFIGS[category]
    except KeyError as exc:
        raise ValueError("Unknown contact category.") from exc


def get_contact_directory_config(category: str) -> ContactDirectoryConfig:
    """Expose immutable config for UI messaging."""
    return _get_contact_directory_config(category)


def list_contact_directory_sections(db: Session) -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = []
    for config in CONTACT_DIRECTORY_CONFIGS.values():
        model = config.model
        join_condition = model.id == config.resume_column
        rows = db.execute(
            select(
                model.id,
                model.value,
                func.count(models.Resume.id).label("usage_count"),
            )
            .select_from(model)
            .outerjoin(models.Resume, join_condition)
            .group_by(model.id)
            .order_by(model.value)
        ).all()
        entries = [
            {
                "id": row.id,
                "value": row.value or "",
                "count": row.usage_count,
            }
            for row in rows
        ]
        sections.append(
            {
                "key": config.key,
                "title": config.title,
                "single_label": config.single_label,
                "description": config.description,
                "count_label": config.count_label,
                "entries": entries,
            }
        )
    return sections


def list_experience_directory_sections(db: Session) -> list[dict[str, Any]]:
    job_title_rows = db.execute(
        select(
            models.Experience.job_title,
            func.count(models.Experience.id).label("usage_count"),
        )
        .group_by(models.Experience.job_title)
        .order_by(models.Experience.job_title)
    ).all()
    employer_rows = db.execute(
        select(
            models.Experience.employer,
            func.count(models.Experience.id).label("usage_count"),
        )
        .group_by(models.Experience.employer)
        .order_by(models.Experience.employer)
    ).all()
    highlight_rows = db.execute(
        select(
            models.Highlight.id,
            models.Highlight.text,
            func.count(models.ExperienceHighlight.experience_id).label("usage_count"),
        )
        .select_from(models.Highlight)
        .outerjoin(
            models.ExperienceHighlight,
            models.ExperienceHighlight.highlight_id == models.Highlight.id,
        )
        .group_by(models.Highlight.id)
        .order_by(models.Highlight.text)
    ).all()

    sections: list[dict[str, Any]] = [
        {
            "key": "job_titles",
            "title": "Job Titles",
            "single_label": "job title",
            "description": "Rename recurring job titles across experiences.",
            "count_label": "Experiences",
            "allow_add": False,
            "entries": [
                {
                    "value": row.job_title or "",
                    "count": row.usage_count,
                }
                for row in job_title_rows
            ],
        },
        {
            "key": "employers",
            "title": "Employers",
            "single_label": "employer",
            "description": "Normalize employer names used throughout resumes.",
            "count_label": "Experiences",
            "allow_add": False,
            "entries": [
                {
                    "value": row.employer or "",
                    "count": row.usage_count,
                }
                for row in employer_rows
            ],
        },
        {
            "key": "highlights",
            "title": "Highlights",
            "single_label": "highlight",
            "description": "Create, edit, or remove reusable highlights.",
            "count_label": "Usages",
            "allow_add": True,
            "entries": [
                {
                    "id": row.id,
                    "value": row.text,
                    "count": row.usage_count,
                }
                for row in highlight_rows
            ],
        },
    ]
    return sections


def create_contact_directory_value(db: Session, category: str, value: str):
    config = _get_contact_directory_config(category)
    record = _get_or_create_contact_value(
        db, config.model, value, required=True, field_label=config.field_label
    )
    db.commit()
    db.refresh(record)
    return record


def update_contact_directory_value(db: Session, category: str, item_id: int, value: str):
    config = _get_contact_directory_config(category)
    trimmed = (value or "").strip()
    if not trimmed:
        raise ValueError(f"{config.field_label} is required.")
    record = db.get(config.model, item_id)
    if record is None:
        raise ValueError(f"{config.field_label} not found.")
    duplicate = db.scalar(
        select(config.model).where(
            config.model.value == trimmed, config.model.id != item_id
        )
    )
    if duplicate:
        raise ValueError(f"{config.field_label} already exists.")
    record.value = trimmed
    db.commit()
    db.refresh(record)
    return record


def delete_contact_directory_value(db: Session, category: str, item_id: int) -> None:
    config = _get_contact_directory_config(category)
    record = db.get(config.model, item_id)
    if record is None:
        raise ValueError(f"{config.field_label} not found.")
    usage = db.scalar(
        select(func.count())
        .select_from(models.Resume)
        .where(config.resume_column == item_id)
    )
    if usage and usage > 0:
        raise ValueError(f"Cannot delete a {config.single_label} that is used by resumes.")
    db.delete(record)
    db.commit()


def rename_job_title(db: Session, original: str, value: str) -> None:
    current = (original or "").strip()
    updated = (value or "").strip()
    if not current:
        raise ValueError("Original job title is required.")
    if not updated:
        raise ValueError("Job title is required.")
    if current == updated:
        return
    exists = db.scalar(
        select(func.count()).select_from(models.Experience).where(models.Experience.job_title == current)
    )
    if not exists:
        raise ValueError("Job title not found.")
    db.execute(
        update(models.Experience).where(models.Experience.job_title == current).values(job_title=updated)
    )
    db.commit()


def rename_employer(db: Session, original: str, value: str) -> None:
    current = (original or "").strip()
    updated = (value or "").strip()
    if not current:
        raise ValueError("Original employer is required.")
    if not updated:
        raise ValueError("Employer is required.")
    if current == updated:
        return
    exists = db.scalar(
        select(func.count()).select_from(models.Experience).where(models.Experience.employer == current)
    )
    if not exists:
        raise ValueError("Employer not found.")
    db.execute(
        update(models.Experience).where(models.Experience.employer == current).values(employer=updated)
    )
    db.commit()


def update_highlight_value(db: Session, highlight_id: int, value: str) -> models.Highlight:
    highlight = db.get(models.Highlight, highlight_id)
    if highlight is None:
        raise ValueError("Highlight not found.")
    text = (value or "").strip()
    if not text:
        raise ValueError("Highlight text is required.")
    duplicate = db.scalar(
        select(models.Highlight).where(
            models.Highlight.text == text,
            models.Highlight.id != highlight_id,
        )
    )
    if duplicate:
        raise ValueError("Highlight already exists.")
    highlight.text = text
    db.commit()
    db.refresh(highlight)
    return highlight


def delete_highlight_value(db: Session, highlight_id: int) -> None:
    highlight = db.get(models.Highlight, highlight_id)
    if highlight is None:
        raise ValueError("Highlight not found.")
    
    # Check usage in experience_highlights (join table) and highlights.experience_id FK
    from_experience_table = db.scalar(
        select(func.count())
        .select_from(models.ExperienceHighlight)
        .where(models.ExperienceHighlight.highlight_id == highlight_id)
    )
    
    if from_experience_table:
        raise ValueError(f"Cannot delete highlight that is used by an experience.")
    
    db.delete(highlight)
    db.commit()


def create_highlight(
    db: Session, payload: schemas.HighlightCreate, experience_id: Optional[int] = None
) -> models.Highlight:
    text = payload.text.strip()
    if not text:
        raise ValueError("Highlight text is required.")
    if experience_id is None:
        raise ValueError("Experience ID is required to create a highlight.")

    existing = db.scalar(
        select(models.Highlight).where(
            models.Highlight.text == text,
            models.Highlight.experience_id == experience_id,
        )
    )
    if existing:
        return existing

    highlight = models.Highlight(text=text, experience_id=experience_id)
    db.add(highlight)
    db.commit()
    db.refresh(highlight)
    return highlight


def list_highlights(db: Session) -> list[models.Highlight]:
    stmt = select(models.Highlight).order_by(models.Highlight.created_at.desc())
    return list(db.scalars(stmt))


def _resolve_highlight(
    db: Session, ref: schemas.HighlightRef, experience_id: Optional[int] = None
) -> models.Highlight:
    if ref.id is not None:
        highlight = db.get(models.Highlight, ref.id)
        if highlight is None:
            raise ValueError(f"Highlight {ref.id} does not exist.")
        if experience_id is not None and highlight.experience_id != experience_id:
            raise ValueError("Highlight belongs to a different experience.")
        return highlight

    text = (ref.text or "").strip()
    stmt = select(models.Highlight).where(models.Highlight.text == text)
    if experience_id is not None:
        stmt = stmt.where(models.Highlight.experience_id == experience_id)
    existing = db.scalar(stmt)
    if existing:
        return existing

    highlight = models.Highlight(text=text, experience_id=experience_id)
    db.add(highlight)
    db.flush()
    return highlight


def _apply_resume_sections(db: Session, resume: models.Resume, payload: schemas.ResumeWrite) -> None:
    resume.educations.clear()
    resume.experiences.clear()
    db.flush()

    for edu_index, education in enumerate(payload.education):
        resume.educations.append(
            models.Education(
                school=education.school,
                degree=education.degree,
                field_of_study=education.field_of_study,
                start_date=education.start_date,
                end_date=education.end_date,
                location=education.location,
                details=education.details,
                display_order=edu_index,
            )
        )

    for exp_index, experience in enumerate(payload.experiences):
        experience_record = models.Experience(
            job_title=experience.job_title,
            employer=experience.employer,
            location=experience.location,
            start_date=experience.start_date,
            end_date=experience.end_date,
            is_current=experience.is_current,
            description=experience.description,
            display_order=exp_index,
        )
        resume.experiences.append(experience_record)
        db.flush()

        for hl_index, highlight_ref in enumerate(experience.highlights):
            highlight = _resolve_highlight(db, highlight_ref, experience_id=experience_record.id)
            experience_record.highlight_links.append(
                models.ExperienceHighlight(highlight=highlight, display_order=hl_index)
            )


def _apply_resume_websites(db: Session, resume: models.Resume, contact_info: schemas.ContactInfo) -> None:
    resume.website_links.clear()
    db.flush()

    raw_values = list(contact_info.websites or [])
    if not raw_values and contact_info.website:
        raw_values = [contact_info.website]

    seen: set[str] = set()
    website_values: list[str] = []
    for value in raw_values:
        cleaned = (value or "").strip()
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        website_values.append(cleaned)

    website_records: list[models.ContactWebsite] = []
    for idx, value in enumerate(website_values):
        website = _get_or_create_contact_value(
            db, models.ContactWebsite, value, field_label="Contact website"
        )
        if website:
            website_records.append(website)
            resume.website_links.append(
                models.ResumeWebsite(website=website, display_order=idx)
            )

    if website_records:
        resume.contact_website_id = website_records[0].id
    else:
        resume.contact_website_id = None


def create_resume(db: Session, payload: schemas.ResumeWrite) -> models.Resume:
    contact = payload.contact_info
    name = _get_or_create_contact_value(
        db, models.ContactName, contact.name, required=True, field_label="Contact name"
    )
    email = _get_or_create_contact_value(
        db, models.ContactEmail, contact.email, required=True, field_label="Contact email"
    )
    phone = _get_or_create_contact_value(
        db, models.ContactPhone, contact.phone, field_label="Contact phone"
    )
    location = _get_or_create_contact_value(
        db, models.ContactLocation, contact.location, field_label="Contact location"
    )
    assert name is not None and email is not None

    resume = models.Resume(
        title=payload.title,
        contact_name_id=name.id,
        contact_email_id=email.id,
        contact_phone_id=phone.id if phone else None,
        contact_location_id=location.id if location else None,
        summary=payload.summary,
    )
    db.add(resume)
    db.flush()
    _apply_resume_sections(db, resume, payload)
    _apply_resume_websites(db, resume, contact)
    db.commit()
    db.refresh(resume)
    return get_resume(db, resume.id)  # type: ignore[return-value]


def list_resumes(db: Session) -> list[models.Resume]:
    stmt = select(models.Resume).options(*resume_load_options).order_by(models.Resume.updated_at.desc())
    return list(db.scalars(stmt))


def get_resume(db: Session, resume_id: int) -> models.Resume | None:
    stmt = select(models.Resume).where(models.Resume.id == resume_id).options(*resume_load_options)
    return db.scalar(stmt)


def update_resume(db: Session, resume_id: int, payload: schemas.ResumeWrite) -> models.Resume | None:
    resume = get_resume(db, resume_id)
    if resume is None:
        return None

    contact = payload.contact_info
    name = _get_or_create_contact_value(
        db, models.ContactName, contact.name, required=True, field_label="Contact name"
    )
    email = _get_or_create_contact_value(
        db, models.ContactEmail, contact.email, required=True, field_label="Contact email"
    )
    phone = _get_or_create_contact_value(
        db, models.ContactPhone, contact.phone, field_label="Contact phone"
    )
    location = _get_or_create_contact_value(
        db, models.ContactLocation, contact.location, field_label="Contact location"
    )
    assert name is not None and email is not None

    resume.title = payload.title
    resume.contact_name_id = name.id
    resume.contact_email_id = email.id
    resume.contact_phone_id = phone.id if phone else None
    resume.contact_location_id = location.id if location else None
    resume.summary = payload.summary
    _apply_resume_sections(db, resume, payload)
    _apply_resume_websites(db, resume, contact)
    db.commit()
    db.refresh(resume)
    return get_resume(db, resume.id)


def delete_resume(db: Session, resume_id: int) -> bool:
    resume = db.get(models.Resume, resume_id)
    if resume is None:
        return False
    db.delete(resume)
    db.commit()
    return True


def to_resume_read(resume: models.Resume) -> schemas.ResumeRead:
    education = [
        schemas.EducationRead(
            id=edu.id,
            school=edu.school,
            degree=edu.degree,
            field_of_study=edu.field_of_study,
            start_date=edu.start_date,
            end_date=edu.end_date,
            location=edu.location,
            details=edu.details,
        )
        for edu in sorted(resume.educations, key=lambda item: item.display_order)
    ]

    experiences: list[schemas.ExperienceRead] = []
    for exp in sorted(resume.experiences, key=lambda item: item.display_order):
        highlights = [
            schemas.HighlightRead(
                id=link.highlight.id,
                text=link.highlight.text,
                experience_id=exp.id,
            )
            for link in sorted(exp.highlight_links, key=lambda item: item.display_order)
        ]
        experiences.append(
            schemas.ExperienceRead(
                id=exp.id,
                job_title=exp.job_title,
                employer=exp.employer,
                location=exp.location,
                start_date=exp.start_date,
                end_date=exp.end_date,
                is_current=exp.is_current,
                description=exp.description,
                highlights=highlights,
            )
        )

    website_links = sorted(resume.website_links, key=lambda item: item.display_order)
    websites = [
        link.website.value
        for link in website_links
        if link.website and link.website.value
    ]

    return schemas.ResumeRead(
        id=resume.id,
        title=resume.title,
        contact_info=schemas.ContactInfo(
            name=resume.contact_name.value if resume.contact_name else "",
            email=resume.contact_email.value if resume.contact_email else "",
            phone=resume.contact_phone.value if resume.contact_phone else None,
            location=resume.contact_location.value if resume.contact_location else None,
            website=websites[0] if websites else resume.contact_website.value if resume.contact_website else None,
            websites=websites,
        ),
        summary=resume.summary,
        education=education,
        experiences=experiences,
        created_at=resume.created_at,
        updated_at=resume.updated_at,
    )
