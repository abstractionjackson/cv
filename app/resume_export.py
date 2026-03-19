from jsonschema import ValidationError as JSONSchemaValidationError, validate

from app import schemas

RESUME_EXPORT_SCHEMA = schemas.ResumeExport.model_json_schema()


def build_validated_export(resume: schemas.ResumeRead) -> dict:
    payload = schemas.ResumeExport(resume=resume).model_dump(mode="json")
    validate(instance=payload, schema=RESUME_EXPORT_SCHEMA)
    return payload


def validate_resume_export(payload: dict) -> schemas.ResumeExport:
    validate(instance=payload, schema=RESUME_EXPORT_SCHEMA)
    return schemas.ResumeExport.model_validate(payload)


def validate_resume_export_error_message(exc: JSONSchemaValidationError) -> str:
    return exc.message or "Resume export does not match the expected schema."
