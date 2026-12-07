import json

from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


ACTIVITY_SCHEMA_PATH = (
    Path(__file__).resolve().parent
    / "schemas"
    / "activity_history_document.schema.json"
)


class InvalidActivityEventError(Exception):
    """Raised when an activity event violates the document schema."""


@lru_cache(maxsize=1)
def get_activity_schema_validator():
    """Load and cache the activity history schema validator."""

    with ACTIVITY_SCHEMA_PATH.open(encoding="utf-8") as schema_file:
        schema = json.load(schema_file)

    Draft202012Validator.check_schema(schema)

    return Draft202012Validator(
        schema,
        format_checker=FormatChecker(),
    )


def validate_activity_event(document):
    """Validate an activity event against the established schema."""

    validator = get_activity_schema_validator()

    if not validator.is_valid(document):
        raise InvalidActivityEventError(
            "The activity event does not match the required schema."
        )

    return document