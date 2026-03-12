from __future__ import annotations

from datetime import date


MONTH_ABBREVIATIONS = [
    "",
    "Jan.",
    "Feb.",
    "Mar.",
    "Apr.",
    "May",
    "Jun.",
    "Jul.",
    "Aug.",
    "Sep.",
    "Oct.",
    "Nov.",
    "Dec.",
]


def ordinal(day: int) -> str:
    if 11 <= day % 100 <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")
    return f"{day}{suffix}"


def format_display_date(value: str | None) -> str:
    if not value:
        return ""
    cleaned = value.strip()
    if not cleaned:
        return ""
    try:
        parsed = date.fromisoformat(cleaned)
    except ValueError:
        parts = cleaned.split("-")
        if len(parts) == 2 and all(part.isdigit() for part in parts):
            year, month = (int(part) for part in parts)
            if 1 <= month <= 12:
                return f"{MONTH_ABBREVIATIONS[month]} {year}"
        if len(parts) == 1 and cleaned.isdigit():
            return cleaned
        return cleaned
    return f"{MONTH_ABBREVIATIONS[parsed.month]} {ordinal(parsed.day)}, {parsed.year}"


def format_date_range(start_date: str | None, end_date: str | None, is_current: bool = False) -> str:
    start = format_display_date(start_date)
    end = "Present" if is_current else format_display_date(end_date)
    return " — ".join(part for part in [start, end] if part)
