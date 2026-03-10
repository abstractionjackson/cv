from jsonschema import validate

from app import schemas

RESUME_EXPORT_SCHEMA = schemas.ResumeExport.model_json_schema()


def build_validated_export(resume: schemas.ResumeRead) -> dict:
    payload = schemas.ResumeExport(resume=resume).model_dump(mode="json")
    validate(instance=payload, schema=RESUME_EXPORT_SCHEMA)
    return payload

