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


def run_highlights_experience_migration(engine: Engine) -> None:
    """
    Ensure every highlight belongs to an experience and enforce a NOT NULL constraint.

    - Adds the experience_id column if needed.
    - Assigns experience_id values using the existing experience_highlights join table.
    - Removes orphan highlights without an owner.
    - Rebuilds the highlights table so experience_id is NOT NULL with a foreign key constraint.
    """
    inspector = inspect(engine)
    if not inspector.has_table("highlights") or not inspector.has_table("experiences"):
        return
    if not inspector.has_table("experience_highlights"):
        # Already transitioned away from the legacy join table; rely on the existing schema.
        return

    highlight_columns = {col["name"]: col for col in inspector.get_columns("highlights")}
    has_experience_column = "experience_id" in highlight_columns
    needs_rebuild = (
        not has_experience_column or highlight_columns.get("experience_id", {}).get("nullable", True)
    )

    with engine.begin() as conn:
        if not has_experience_column:
            conn.exec_driver_sql("ALTER TABLE highlights ADD COLUMN experience_id INTEGER")
        conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS idx_highlights_experience_id ON highlights(experience_id)")

        conn.execute(
            text(
                """
                UPDATE highlights
                SET experience_id = (
                    SELECT eh.experience_id
                    FROM experience_highlights eh
                    WHERE eh.highlight_id = highlights.id
                    LIMIT 1
                )
                WHERE EXISTS (
                    SELECT 1
                    FROM experience_highlights eh
                    WHERE eh.highlight_id = highlights.id
                )
                """
            )
        )

        conn.execute(text("DELETE FROM highlights WHERE experience_id IS NULL"))

        if needs_rebuild:
            conn.exec_driver_sql("DROP INDEX IF EXISTS idx_highlights_experience_id")
            conn.exec_driver_sql("PRAGMA foreign_keys = OFF")
            conn.exec_driver_sql("ALTER TABLE highlights RENAME TO highlights_old")
            conn.exec_driver_sql(
                """
                CREATE TABLE highlights (
                    id INTEGER NOT NULL,
                    text TEXT NOT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
                    experience_id INTEGER NOT NULL,
                    PRIMARY KEY (id),
                    UNIQUE (text, experience_id),
                    FOREIGN KEY (experience_id) REFERENCES experiences(id) ON DELETE CASCADE
                )
                """
            )
            conn.exec_driver_sql(
                """
                INSERT INTO highlights (id, text, created_at, experience_id)
                SELECT id, text, created_at, experience_id FROM highlights_old
                """
            )
            conn.exec_driver_sql("DROP TABLE highlights_old")
            conn.exec_driver_sql("CREATE INDEX idx_highlights_experience_id ON highlights(experience_id)")
            conn.exec_driver_sql("PRAGMA foreign_keys = ON")


def run_contact_info_migration(engine: Engine) -> None:
    """Migrate legacy resume contact fields into the new normalized structure."""
    inspector = inspect(engine)
    if not inspector.has_table("resumes"):
        return

    resume_columns = {col["name"] for col in inspector.get_columns("resumes")}
    needs_new_columns = "contact_name_id" not in resume_columns

    old_columns = {
        "contact_name",
        "contact_email",
        "contact_phone",
        "contact_location",
        "contact_linkedin",
        "contact_website",
    }
    legacy_columns_present = old_columns & resume_columns
    needs_rebuild = bool(legacy_columns_present)
    should_run_migration = needs_new_columns or bool(legacy_columns_present)

    # Ensure the new contact tables exist before transferring data.
    for table, *_ in CONTACT_TABLES:
        table.__table__.create(bind=engine, checkfirst=True)

    if should_run_migration:
        with engine.begin() as conn:
            if needs_new_columns:
                for column_name in CONTACT_COLUMN_NAMES:
                    conn.exec_driver_sql(f"ALTER TABLE resumes ADD COLUMN {column_name} INTEGER")

            # Populate lookup tables with any values we have not seen yet.
            for _, table_name, legacy_column in CONTACT_TABLES:
                if legacy_column not in legacy_columns_present:
                    continue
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
                if legacy_column not in legacy_columns_present:
                    continue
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

    if needs_rebuild:
        _rebuild_resumes_table(engine)


def _rebuild_resumes_table(engine: Engine) -> None:
    """Recreate the resumes table without legacy contact columns."""
    with engine.begin() as conn:
        conn.exec_driver_sql("ALTER TABLE resumes RENAME TO resumes_old")
        conn.exec_driver_sql(
            """
            CREATE TABLE resumes (
                id INTEGER NOT NULL,
                title VARCHAR(200) NOT NULL,
                contact_name_id INTEGER NOT NULL,
                contact_email_id INTEGER NOT NULL,
                contact_phone_id INTEGER,
                contact_location_id INTEGER,
                contact_website_id INTEGER,
                summary TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
                PRIMARY KEY (id),
                FOREIGN KEY(contact_name_id) REFERENCES contact_names (id),
                FOREIGN KEY(contact_email_id) REFERENCES contact_emails (id),
                FOREIGN KEY(contact_phone_id) REFERENCES contact_phones (id),
                FOREIGN KEY(contact_location_id) REFERENCES contact_locations (id),
                FOREIGN KEY(contact_website_id) REFERENCES contact_websites (id)
            )
            """
        )
        conn.exec_driver_sql(
            """
            INSERT INTO resumes (
                id,
                title,
                contact_name_id,
                contact_email_id,
                contact_phone_id,
                contact_location_id,
                contact_website_id,
                summary,
                created_at,
                updated_at
            )
            SELECT
                id,
                title,
                contact_name_id,
                contact_email_id,
                contact_phone_id,
                contact_location_id,
                contact_website_id,
                summary,
                created_at,
                updated_at
            FROM resumes_old
            """
        )
        conn.exec_driver_sql("DROP TABLE resumes_old")
        conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_resumes_id ON resumes (id)")
