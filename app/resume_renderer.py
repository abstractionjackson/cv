from __future__ import annotations

from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.presentation import format_date_range, format_display_date
from app import schemas

try:
    from weasyprint import CSS, HTML
except ImportError:  # pragma: no cover - exercised through endpoint error handling
    CSS = None
    HTML = None


PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_ENV = Environment(
    loader=FileSystemLoader(PROJECT_ROOT / "templates"),
    autoescape=select_autoescape(["html", "xml"]),
)
TEMPLATE_ENV.globals["format_date_range"] = format_date_range
TEMPLATE_ENV.filters["format_display_date"] = format_display_date
PDF_TEMPLATE = "pdf/resume.html"
PDF_STYLESHEET = PROJECT_ROOT / "static" / "resume_pdf.css"


def _template_context(payload: schemas.ResumeExport) -> dict[str, Any]:
    resume = payload.resume
    contact = resume.contact_info
    website_items = (
        contact.websites
        if contact.websites
        else ([contact.website] if contact.website else [])
    )
    contact_items = [
        item
        for item in [
            contact.email,
            contact.phone,
            contact.location,
        ]
        if item
    ]
    contact_items.extend(website_items)
    return {
        "resume": resume,
        "contact": contact,
        "contact_items": contact_items,
    }


def render_resume_html(payload: dict[str, Any] | schemas.ResumeExport) -> str:
    export_payload = payload if isinstance(payload, schemas.ResumeExport) else schemas.ResumeExport.model_validate(payload)
    template = TEMPLATE_ENV.get_template(PDF_TEMPLATE)
    return template.render(**_template_context(export_payload))


def render_resume_pdf(payload: dict[str, Any] | schemas.ResumeExport) -> bytes:
    if HTML is None or CSS is None:
        raise RuntimeError(
            "PDF rendering dependencies are not installed. Install project dependencies, including weasyprint."
        )
    html = render_resume_html(payload)
    document = HTML(string=html, base_url=str(PROJECT_ROOT))
    return document.write_pdf(stylesheets=[CSS(filename=str(PDF_STYLESHEET))])
