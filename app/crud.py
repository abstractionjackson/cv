from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app import models, schemas

resume_load_options = (
    selectinload(models.Resume.educations),
    selectinload(models.Resume.experiences)
    .selectinload(models.Experience.highlight_links)
    .selectinload(models.ExperienceHighlight.highlight),
)


def create_highlight(db: Session, payload: schemas.HighlightCreate) -> models.Highlight:
    text = payload.text.strip()
    existing = db.scalar(select(models.Highlight).where(models.Highlight.text == text))
    if existing:
        return existing

    highlight = models.Highlight(text=text)
    db.add(highlight)
    db.commit()
    db.refresh(highlight)
    return highlight


def list_highlights(db: Session) -> list[models.Highlight]:
    stmt = select(models.Highlight).order_by(models.Highlight.created_at.desc())
    return list(db.scalars(stmt))


def _resolve_highlight(db: Session, ref: schemas.HighlightRef) -> models.Highlight:
    if ref.id is not None:
        highlight = db.get(models.Highlight, ref.id)
        if highlight is None:
            raise ValueError(f"Highlight {ref.id} does not exist.")
        return highlight

    text = (ref.text or "").strip()
    existing = db.scalar(select(models.Highlight).where(models.Highlight.text == text))
    if existing:
        return existing

    highlight = models.Highlight(text=text)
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
            highlight = _resolve_highlight(db, highlight_ref)
            experience_record.highlight_links.append(
                models.ExperienceHighlight(highlight=highlight, display_order=hl_index)
            )


def create_resume(db: Session, payload: schemas.ResumeWrite) -> models.Resume:
    resume = models.Resume(
        title=payload.title,
        contact_name=payload.contact_info.name,
        contact_email=payload.contact_info.email,
        contact_phone=payload.contact_info.phone,
        contact_location=payload.contact_info.location,
        contact_linkedin=payload.contact_info.linkedin,
        contact_website=payload.contact_info.website,
        summary=payload.summary,
    )
    db.add(resume)
    db.flush()
    _apply_resume_sections(db, resume, payload)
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

    resume.title = payload.title
    resume.contact_name = payload.contact_info.name
    resume.contact_email = payload.contact_info.email
    resume.contact_phone = payload.contact_info.phone
    resume.contact_location = payload.contact_info.location
    resume.contact_linkedin = payload.contact_info.linkedin
    resume.contact_website = payload.contact_info.website
    resume.summary = payload.summary
    _apply_resume_sections(db, resume, payload)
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
            schemas.HighlightRead(id=link.highlight.id, text=link.highlight.text)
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

    return schemas.ResumeRead(
        id=resume.id,
        title=resume.title,
        contact_info=schemas.ContactInfo(
            name=resume.contact_name,
            email=resume.contact_email,
            phone=resume.contact_phone,
            location=resume.contact_location,
            linkedin=resume.contact_linkedin,
            website=resume.contact_website,
        ),
        summary=resume.summary,
        education=education,
        experiences=experiences,
        created_at=resume.created_at,
        updated_at=resume.updated_at,
    )

