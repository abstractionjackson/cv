from __future__ import annotations

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from app import models


CONTACT_TABLES = [
    (models.ContactName, "contact_names", "contact_name"),
    (models.ContactEmail, "contact_emails", "contact_email"),
    (models.ContactPhone, "contact_phones", "contact_phone"),
    (models.ContactLocation, "contact_locations", "contact_location"),
    (models.ContactWebsite, "contact_websites", "contact_website"),
]

CONTACT_COLUMN_NAMES = [
    "contact_name_id",
    "contact_email_id",
    "contact_phone_id",
    "contact_location_id",
    "contact_website_id",
]


def run_contact_info_migration(engine: Engine) -> None:
    """Migrate legacy resume contact fields into the new normalized structure."""
    inspector = inspect(engine)
    if not inspector.has_table("resumes"):
        return

    resume_columns = {col["name"] for col in inspector.get_columns("resumes")}
    needs_new_columns = "contact_name_id" not in resume_columns

    # Ensure the new contact tables exist before transferring data.
    for table, *_ in CONTACT_TABLES:
        table.__table__.create(bind=engine, checkfirst=True)

    with engine.begin() as conn:
        if needs_new_columns:
            for column_name in CONTACT_COLUMN_NAMES:
                conn.exec_driver_sql(f"ALTER TABLE resumes ADD COLUMN {column_name} INTEGER")

        # Populate lookup tables with any values we have not seen yet.
        for _, table_name, legacy_column in CONTACT_TABLES:
            conn.execute(
                text(
                    f"""
                    INSERT OR IGNORE INTO {table_name} (value)
                    SELECT DISTINCT {legacy_column}
                    FROM resumes
                    WHERE {legacy_column} IS NOT NULL AND TRIM({legacy_column}) <> ''
                    """
                )
            )

        # Assign foreign keys for any resume rows that still need them.
        for idx, (_, table_name, legacy_column) in enumerate(CONTACT_TABLES):
            column_name = CONTACT_COLUMN_NAMES[idx]
            conn.execute(
                text(
                    f"""
                    UPDATE resumes
                    SET {column_name} = (
                        SELECT id FROM {table_name}
                        WHERE {table_name}.value = resumes.{legacy_column}
                    )
                    WHERE ({legacy_column} IS NOT NULL AND TRIM({legacy_column}) <> '')
                      AND ({column_name} IS NULL OR {column_name} NOT IN (SELECT id FROM {table_name}))
                    """
                )
            )
