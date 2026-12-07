from copy import deepcopy
from datetime import datetime, timezone
from uuid import UUID

from bson import ObjectId


# UUID fields defined by the activity document schema.
ROOT_UUID_FIELDS = frozenset({
    "event_id",
    "actor_id",
})

DATA_UUID_FIELDS = frozenset({
    "user_id",
    "role_id",
    "permission_id",
    "profile_id",
    "category_id",
    "food_id",
    "consumption_id",
    "request_id",
})

METADATA_UUID_FIELDS = frozenset({
    "correlation_id",
    "source_event_id",
})


def _convert_uuid_fields(document, field_names):
    """Convert explicitly defined UUID fields into Python UUID objects."""

    for field_name in field_names:
        if field_name in document:
            value = document[field_name]

            if value is not None:
                document[field_name] = UUID(value)


def activity_document_to_bson(document):
    """Convert a validated activity document into BSON-compatible values."""

    bson_document = deepcopy(document)

    # Normalize omitted metadata.
    bson_document.setdefault("metadata", {})

    # Convert root UUID fields.
    _convert_uuid_fields(
        bson_document,
        ROOT_UUID_FIELDS,
    )

    # Convert event-specific UUID fields.
    _convert_uuid_fields(
        bson_document["data"],
        DATA_UUID_FIELDS,
    )

    # Convert optional metadata UUID fields.
    _convert_uuid_fields(
        bson_document["metadata"],
        METADATA_UUID_FIELDS,
    )

    # Preserve the original event timestamp in UTC.
    bson_document["timestamp"] = datetime.fromisoformat(
        bson_document["timestamp"].replace("Z", "+00:00")
    ).astimezone(timezone.utc)

    # Normalize JSON Schema integer values to Python integers.
    for field_name in ("attempt_number", "attempt_count"):
        if field_name in bson_document["data"]:
            bson_document["data"][field_name] = int(
                bson_document["data"][field_name]
            )

    if "duration_ms" in bson_document["metadata"]:
        bson_document["metadata"]["duration_ms"] = int(
            bson_document["metadata"]["duration_ms"]
        )

    return bson_document


def _serialize_bson_value(value):
    """Recursively convert BSON-compatible values into JSON values."""

    if isinstance(value, UUID):
        return str(value)

    if isinstance(value, ObjectId):
        return str(value)

    if isinstance(value, datetime):
        # PyMongo may return naive datetime values representing UTC.
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)

        return (
            value.astimezone(timezone.utc)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z")
        )

    if isinstance(value, dict):
        return {
            key: _serialize_bson_value(item)
            for key, item in value.items()
        }

    if isinstance(value, list):
        return [
            _serialize_bson_value(item)
            for item in value
        ]

    return value


def activity_document_to_json(document):
    """Convert a stored activity document into JSON-compatible values."""

    json_document = _serialize_bson_value(document)

    # Preserve the normalized document contract.
    json_document.setdefault("metadata", {})

    return json_document