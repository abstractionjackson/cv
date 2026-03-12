from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any
from urllib import error, request

from app import schemas

SUMMARY_SYSTEM_PROMPT = (
    "Summarize this professional experience in 2 to 3 complete sentences. "
    "The summary will appear on a candidate's professional resume, and should cast the candidate in a positive light"
    "The tone of the summary should be professional"
    "the content summary should be concise, and comprehensive"
    "Return only the final summary. Do not include reasoning, analysis, bullets, or a preamble."
)


class SummaryGenerationError(RuntimeError):
    pass


@dataclass(frozen=True)
class SummaryGenerationConfig:
    provider: str
    ollama_url: str
    ollama_model: str


def _get_config() -> SummaryGenerationConfig:
    return SummaryGenerationConfig(
        provider=os.getenv("CV_SUMMARY_PROVIDER", "ollama").strip().lower() or "ollama",
        ollama_url=(os.getenv("CV_OLLAMA_URL", "http://127.0.0.1:11434")).rstrip("/"),
        ollama_model=os.getenv("CV_OLLAMA_MODEL", "gemma").strip() or "gemma",
    )


def _format_experience_dates(experience: schemas.ExperienceBase) -> str:
    if experience.is_current:
        end_date = "Present"
    else:
        end_date = experience.end_date or ""
    return " — ".join(part for part in [experience.start_date or "", end_date] if part)


def _build_resume_context(resume: schemas.ResumeWrite) -> str:
    details: list[str] = []

    for index, experience in enumerate(resume.experiences, start=1):
        bullet_points = [item.text.strip() for item in experience.highlights if item.text and item.text.strip()]
        description = (experience.description or "").strip()
        has_meaningful_content = bool(description or bullet_points)
        if not has_meaningful_content:
            continue

        lines = [
            f"Experience {index}",
            f"Role: {experience.job_title} at {experience.employer}",
        ]

        if experience.location:
            lines.append(f"Location: {experience.location}")

        dates = _format_experience_dates(experience)
        if dates:
            lines.append(f"Dates: {dates}")

        if description:
            lines.append(f"Description: {description}")

        if bullet_points:
            lines.append("Highlights:")
            lines.extend(f"- {item}" for item in bullet_points)

        details.append("\n".join(lines))

    if not details:
        raise ValueError("At least one experience description or highlight is required to generate a summary.")

    return "\n\n".join(details)


def _generate_with_ollama(context: str, config: SummaryGenerationConfig) -> str:
    payload = json.dumps(
        {
            "model": config.ollama_model,
            "stream": False,
            "options": {
                "temperature": 0.2,
                "num_predict": 96,
            },
            "messages": [
                {"role": "system", "content": SUMMARY_SYSTEM_PROMPT},
                {"role": "user", "content": context},
            ],
        }
    ).encode("utf-8")

    http_request = request.Request(
        f"{config.ollama_url}/api/chat",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with request.urlopen(http_request) as response:
            raw_response = response.read().decode("utf-8")
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace").strip()
        message = f"Ollama request failed with status {exc.code}."
        if detail:
            message = f"{message} {detail}"
        raise SummaryGenerationError(message) from exc
    except error.URLError as exc:
        raise SummaryGenerationError("Could not reach Ollama. Check that the local service is running.") from exc

    try:
        parsed: dict[str, Any] = json.loads(raw_response)
    except json.JSONDecodeError as exc:
        raise SummaryGenerationError("Ollama returned an invalid JSON response.") from exc

    message = parsed.get("message")
    if not isinstance(message, dict):
        raise SummaryGenerationError("Ollama response did not include a message payload.")

    content = message.get("content")
    if not isinstance(content, str) or not content.strip():
        raise SummaryGenerationError("Ollama response did not include summary text.")

    return content.strip()


def generate_summary(resume: schemas.ResumeWrite) -> str:
    config = _get_config()
    context = _build_resume_context(resume)

    if config.provider != "ollama":
        raise SummaryGenerationError(f"Unsupported summary provider: {config.provider}.")

    return _generate_with_ollama(context, config)
