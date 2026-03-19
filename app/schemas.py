from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ContactInfo(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    email: str = Field(min_length=3, max_length=255)
    phone: Optional[str] = Field(default=None, max_length=50)
    location: Optional[str] = Field(default=None, max_length=120)
    website: Optional[str] = Field(default=None, max_length=255)
    websites: list[str] = Field(default_factory=list)


class HighlightCreate(BaseModel):
    text: str = Field(min_length=1)
    experience_id: Optional[int] = Field(
        default=None,
        description="ID of the experience to associate this highlight with (optional)",
    )


class HighlightRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    text: str
    experience_id: Optional[int] = None


class HighlightRef(BaseModel):
    id: Optional[int] = None
    text: Optional[str] = None

    @model_validator(mode="after")
    def require_id_or_text(self) -> "HighlightRef":
        if self.id is None and (self.text is None or not self.text.strip()):
            raise ValueError("A highlight requires either an id or text.")
        return self


class EducationBase(BaseModel):
    school: str = Field(min_length=1, max_length=200)
    degree: str = Field(min_length=1, max_length=200)
    field_of_study: Optional[str] = Field(default=None, max_length=200)
    start_date: Optional[str] = Field(default=None, max_length=30)
    end_date: Optional[str] = Field(default=None, max_length=30)
    location: Optional[str] = Field(default=None, max_length=120)
    details: Optional[str] = None


class EducationRead(EducationBase):
    id: int

    model_config = ConfigDict(from_attributes=True)


class ExperienceBase(BaseModel):
    job_title: str = Field(min_length=1, max_length=200)
    employer: str = Field(min_length=1, max_length=200)
    location: Optional[str] = Field(default=None, max_length=120)
    start_date: Optional[str] = Field(default=None, max_length=30)
    end_date: Optional[str] = Field(default=None, max_length=30)
    is_current: bool = False
    description: Optional[str] = None
    highlights: list[HighlightRef] = Field(default_factory=list)


class ExperienceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_title: str
    employer: str
    location: Optional[str]
    start_date: Optional[str]
    end_date: Optional[str]
    is_current: bool
    description: Optional[str]
    highlights: list[HighlightRead] = Field(default_factory=list)


class ResumeWrite(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    contact_info: ContactInfo
    summary: Optional[str] = None
    education: list[EducationBase] = Field(default_factory=list)
    experiences: list[ExperienceBase] = Field(default_factory=list)


class SummaryGenerateRequest(BaseModel):
    resume: ResumeWrite


class SummaryGenerateResponse(BaseModel):
    summary: str = Field(min_length=1)


class ResumeRead(BaseModel):
    id: int
    title: str
    contact_info: ContactInfo
    summary: Optional[str]
    education: list[EducationRead]
    experiences: list[ExperienceRead]
    created_at: datetime
    updated_at: datetime


class ResumeExport(BaseModel):
    schema_version: Literal["1.0"] = "1.0"
    resume: ResumeRead
