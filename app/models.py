from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class ContactName(Base):
    __tablename__ = "contact_names"
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    value: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    resumes: Mapped[list["Resume"]] = relationship(back_populates="contact_name")


class ContactEmail(Base):
    __tablename__ = "contact_emails"
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    value: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    resumes: Mapped[list["Resume"]] = relationship(back_populates="contact_email")


class ContactPhone(Base):
    __tablename__ = "contact_phones"
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    value: Mapped[str] = mapped_column(String(50), unique=True, nullable=True)
    resumes: Mapped[list["Resume"]] = relationship(back_populates="contact_phone")


class ContactLocation(Base):
    __tablename__ = "contact_locations"
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    value: Mapped[str] = mapped_column(String(120), unique=True, nullable=True)
    resumes: Mapped[list["Resume"]] = relationship(back_populates="contact_location")


class ContactWebsite(Base):
    __tablename__ = "contact_websites"
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    value: Mapped[str] = mapped_column(String(255), unique=True, nullable=True)
    resumes: Mapped[list["Resume"]] = relationship(back_populates="contact_website")


class Resume(Base):
    __tablename__ = "resumes"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    contact_name_id: Mapped[int] = mapped_column(ForeignKey("contact_names.id"), nullable=False)
    contact_email_id: Mapped[int] = mapped_column(ForeignKey("contact_emails.id"), nullable=False)
    contact_phone_id: Mapped[Optional[int]] = mapped_column(ForeignKey("contact_phones.id"), nullable=True)
    contact_location_id: Mapped[Optional[int]] = mapped_column(ForeignKey("contact_locations.id"), nullable=True)
    contact_website_id: Mapped[Optional[int]] = mapped_column(ForeignKey("contact_websites.id"), nullable=True)
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    educations: Mapped[list["Education"]] = relationship(
        back_populates="resume", cascade="all, delete-orphan", order_by="Education.display_order"
    )
    experiences: Mapped[list["Experience"]] = relationship(
        back_populates="resume", cascade="all, delete-orphan", order_by="Experience.display_order"
    )
    contact_name: Mapped["ContactName"] = relationship(back_populates="resumes")
    contact_email: Mapped["ContactEmail"] = relationship(back_populates="resumes")
    contact_phone: Mapped[Optional["ContactPhone"]] = relationship(back_populates="resumes")
    contact_location: Mapped[Optional["ContactLocation"]] = relationship(back_populates="resumes")
    contact_website: Mapped[Optional["ContactWebsite"]] = relationship(back_populates="resumes")
    website_links: Mapped[list["ResumeWebsite"]] = relationship(
        back_populates="resume",
        cascade="all, delete-orphan",
        order_by="ResumeWebsite.display_order",
    )


class ResumeWebsite(Base):
    __tablename__ = "resume_websites"

    resume_id: Mapped[int] = mapped_column(
        ForeignKey("resumes.id", ondelete="CASCADE"), primary_key=True
    )
    website_id: Mapped[int] = mapped_column(
        ForeignKey("contact_websites.id", ondelete="CASCADE"), primary_key=True
    )
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    resume: Mapped["Resume"] = relationship(back_populates="website_links")
    website: Mapped["ContactWebsite"] = relationship()


class Education(Base):
    __tablename__ = "educations"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    resume_id: Mapped[int] = mapped_column(ForeignKey("resumes.id", ondelete="CASCADE"), index=True)
    school: Mapped[str] = mapped_column(String(200), nullable=False)
    degree: Mapped[str] = mapped_column(String(200), nullable=False)
    field_of_study: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    start_date: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    end_date: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    location: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    resume: Mapped["Resume"] = relationship(back_populates="educations")


class Experience(Base):
    __tablename__ = "experiences"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    resume_id: Mapped[int] = mapped_column(ForeignKey("resumes.id", ondelete="CASCADE"), index=True)
    job_title: Mapped[str] = mapped_column(String(200), nullable=False)
    employer: Mapped[str] = mapped_column(String(200), nullable=False)
    location: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    start_date: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    end_date: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    resume: Mapped["Resume"] = relationship(back_populates="experiences")
    highlight_links: Mapped[list["ExperienceHighlight"]] = relationship(
        back_populates="experience",
        cascade="all, delete-orphan",
        order_by="ExperienceHighlight.display_order",
    )
    highlights: Mapped[list["Highlight"]] = relationship(
        back_populates="experience",
        order_by="Highlight.created_at",
        passive_deletes=True,
    )


class ExperienceHighlight(Base):
    __tablename__ = "experience_highlights"

    experience_id: Mapped[int] = mapped_column(
        ForeignKey("experiences.id", ondelete="CASCADE"), primary_key=True
    )
    highlight_id: Mapped[int] = mapped_column(
        ForeignKey("highlights.id", ondelete="RESTRICT"), primary_key=True
    )
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    experience: Mapped["Experience"] = relationship(back_populates="highlight_links")
    highlight: Mapped["Highlight"] = relationship(back_populates="highlight_links")


class Highlight(Base):
    __tablename__ = "highlights"
    __table_args__ = (
        UniqueConstraint("text", "experience_id", name="uq_highlights_text_experience"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    experience_id: Mapped[int] = mapped_column(
        ForeignKey("experiences.id", ondelete="CASCADE"), index=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    experience: Mapped["Experience"] = relationship(back_populates="highlights")
    highlight_links: Mapped[list["ExperienceHighlight"]] = relationship(
        back_populates="highlight"
    )
