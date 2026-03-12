from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Response, status
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from app import crud, models, resume_export, schemas
from app.database import Base, engine, get_db
from app.ui import router as ui_router
from app.migrations import run_contact_info_migration


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    run_contact_info_migration(engine)
    yield


app = FastAPI(
    title="cv API",
    description="API for managing professional resume data and JSON schema validated exports.",
    version="0.1.0",
    lifespan=lifespan,
)
app.mount("/static", StaticFiles(directory="static"), name="static")
app.include_router(ui_router)


@app.get("/health")
def healthcheck() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/highlights", response_model=schemas.HighlightRead, status_code=status.HTTP_201_CREATED)
def create_highlight(payload: schemas.HighlightCreate, db: Session = Depends(get_db)) -> models.Highlight:
    try:
        return crud.create_highlight(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@app.get("/highlights", response_model=list[schemas.HighlightRead])
def list_highlights(db: Session = Depends(get_db)) -> list[models.Highlight]:
    return crud.list_highlights(db)


@app.post("/resumes", response_model=schemas.ResumeRead, status_code=status.HTTP_201_CREATED)
def create_resume(payload: schemas.ResumeWrite, db: Session = Depends(get_db)) -> schemas.ResumeRead:
    try:
        resume = crud.create_resume(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return crud.to_resume_read(resume)


@app.get("/resumes", response_model=list[schemas.ResumeRead])
def list_resumes(db: Session = Depends(get_db)) -> list[schemas.ResumeRead]:
    return [crud.to_resume_read(resume) for resume in crud.list_resumes(db)]


@app.get("/resumes/{resume_id}", response_model=schemas.ResumeRead)
def get_resume(resume_id: int, db: Session = Depends(get_db)) -> schemas.ResumeRead:
    resume = crud.get_resume(db, resume_id)
    if resume is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
    return crud.to_resume_read(resume)


@app.put("/resumes/{resume_id}", response_model=schemas.ResumeRead)
def update_resume(
    resume_id: int, payload: schemas.ResumeWrite, db: Session = Depends(get_db)
) -> schemas.ResumeRead:
    try:
        resume = crud.update_resume(db, resume_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if resume is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
    return crud.to_resume_read(resume)


@app.delete("/resumes/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_resume(resume_id: int, db: Session = Depends(get_db)) -> Response:
    deleted = crud.delete_resume(db, resume_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/resumes/{resume_id}/export", response_model=schemas.ResumeExport)
def export_resume(resume_id: int, db: Session = Depends(get_db)) -> dict:
    resume = crud.get_resume(db, resume_id)
    if resume is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
    return resume_export.build_validated_export(crud.to_resume_read(resume))


@app.get("/schemas/resume-export")
def get_resume_export_schema() -> dict:
    return resume_export.RESUME_EXPORT_SCHEMA
