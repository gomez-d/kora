"""Build and validate Business activity event documents."""

from copy import deepcopy
from datetime import datetime, timezone
from uuid import UUID, uuid4

from activity.event_catalog import (
    SERVICE_NAME,
    ALLOWED_EVENTS,
    EVENT_CATEGORIES,
    NUTRITIONAL_PROFILE_CREATED,
    NUTRITIONAL_PROFILE_UPDATED,
    FOOD_CATEGORY_CREATED,
    FOOD_CREATED,
    FOOD_UPDATED,
    FOOD_DELETED,
    CONSUMPTION_CREATED,
    CONSUMPTION_UPDATED,
    FOOD_RECOGNITION_REQUESTED,
    FOOD_RECOGNITION_CONFIRMED,
    FOOD_RECOGNITION_REJECTED,
    LLM_RECOMMENDATION_REQUESTED,
)


# Required data fields for each authorized event.
EVENT_DATA_FIELDS = {
    NUTRITIONAL_PROFILE_CREATED: {
        "user_id",
        "profile_id",
    },
    NUTRITIONAL_PROFILE_UPDATED: {
        "user_id",
        "profile_id",
        "modified_fields",
    },
    FOOD_CATEGORY_CREATED: {
        "category_id",
    },
    FOOD_CREATED: {
        "food_id",
    },
    FOOD_UPDATED: {
        "food_id",
        "modified_fields",
    },
    FOOD_DELETED: {
        "food_id",
    },
    CONSUMPTION_CREATED: {
        "user_id",
        "consumption_id",
    },
    CONSUMPTION_UPDATED: {
        "user_id",
        "consumption_id",
        "modified_fields",
    },
    FOOD_RECOGNITION_REQUESTED: {
        "user_id",
        "request_id",
    },
    FOOD_RECOGNITION_CONFIRMED: {
        "user_id",
        "request_id",
    },
    FOOD_RECOGNITION_REJECTED: {
        "user_id",
        "request_id",
    },
    LLM_RECOMMENDATION_REQUESTED: {
        "user_id",
        "request_id",
    },
}


# Fields containing UUID identifiers.
UUID_DATA_FIELDS = frozenset({
    "user_id",
    "profile_id",
    "category_id",
    "food_id",
    "consumption_id",
    "request_id",
})


# Fields authorized for update activity events.
ALLOWED_MODIFIED_FIELDS = {
    NUTRITIONAL_PROFILE_UPDATED: frozenset({
        "sex",
        "weight",
        "height",
        "activity_level",
    }),
    FOOD_UPDATED: frozenset({
        "category_id",
        "name",
        "description",
        "serving_size",
        "serving_unit",
        "nutrients",
    }),
    CONSUMPTION_UPDATED: frozenset({
        "consumed_at",
        "notes",
    }),
}


# Events that must be performed by the related user.
SELF_ACTOR_EVENTS = frozenset({
    NUTRITIONAL_PROFILE_CREATED,
    NUTRITIONAL_PROFILE_UPDATED,
    CONSUMPTION_CREATED,
    CONSUMPTION_UPDATED,
    FOOD_RECOGNITION_REQUESTED,
    FOOD_RECOGNITION_CONFIRMED,
    FOOD_RECOGNITION_REJECTED,
    LLM_RECOMMENDATION_REQUESTED,
})


# Authorized optional metadata fields.
ALLOWED_METADATA_FIELDS = frozenset({
    "correlation_id",
    "source_event_id",
    "duration_ms",
})


MAX_MODIFIED_FIELDS = 32
MAX_DURATION_MS = 9007199254740991


def _normalize_uuid(value, field_name):
    """Convert a UUID value to its canonical string representation."""

    try:
        return str(UUID(str(value)))

    except (ValueError, TypeError, AttributeError):
        raise ValueError(
            f"Invalid UUID for field: {field_name}."
        ) from None


def _build_timestamp():
    """Generate a UTC timestamp with millisecond precision."""

    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def _validate_event(event):
    """Verify that the event belongs to the Business catalog."""

    if not isinstance(event, str) or event not in ALLOWED_EVENTS:
        raise ValueError("Unauthorized activity event.")


def _validate_actor(actor_id):
    """Validate the authenticated activity actor."""

    if actor_id is None:
        raise ValueError("Activity actor is required.")

    return _normalize_uuid(actor_id, "actor_id")


def _validate_modified_fields(event, fields):
    """Validate and normalize the names of modified fields."""

    allowed_fields = ALLOWED_MODIFIED_FIELDS.get(event)

    if allowed_fields is None:
        raise ValueError(
            "Modified fields are not allowed for this event."
        )

    if not isinstance(fields, list):
        raise ValueError("Modified fields must be a list.")

    if not 1 <= len(fields) <= MAX_MODIFIED_FIELDS:
        raise ValueError("Invalid number of modified fields.")

    if any(not isinstance(field, str) for field in fields):
        raise ValueError("Modified fields must contain strings.")

    if len(fields) != len(set(fields)):
        raise ValueError("Duplicate modified fields are not allowed.")

    if not set(fields).issubset(allowed_fields):
        raise ValueError("Unauthorized modified fields.")

    return sorted(fields)


def _validate_data(event, data):
    """Validate event-specific data against the authorized contract."""

    if not isinstance(data, dict):
        raise ValueError("Activity data must be an object.")

    expected_fields = EVENT_DATA_FIELDS[event]

    if set(data) != expected_fields:
        raise ValueError("Invalid activity data fields.")

    normalized_data = deepcopy(data)

    for field in UUID_DATA_FIELDS.intersection(normalized_data):
        normalized_data[field] = _normalize_uuid(
            normalized_data[field],
            field,
        )

    if "modified_fields" in normalized_data:
        normalized_data["modified_fields"] = (
            _validate_modified_fields(
                event,
                normalized_data["modified_fields"],
            )
        )

    return normalized_data


def _validate_actor_consistency(event, actor_id, data):
    """Verify ownership consistency for user-specific events."""

    if event in SELF_ACTOR_EVENTS:
        if actor_id != data.get("user_id"):
            raise ValueError(
                "Activity actor must match the related user."
            )


def _validate_metadata(metadata):
    """Validate and normalize optional activity metadata."""

    if metadata is None:
        return {}

    if not isinstance(metadata, dict):
        raise ValueError("Activity metadata must be an object.")

    if not set(metadata).issubset(ALLOWED_METADATA_FIELDS):
        raise ValueError("Unauthorized activity metadata fields.")

    normalized_metadata = deepcopy(metadata)

    for field in ("correlation_id", "source_event_id"):
        if field in normalized_metadata:
            normalized_metadata[field] = _normalize_uuid(
                normalized_metadata[field],
                field,
            )

    if "duration_ms" in normalized_metadata:
        duration = normalized_metadata["duration_ms"]

        if (
            type(duration) is not int
            or not 0 <= duration <= MAX_DURATION_MS
        ):
            raise ValueError("Invalid activity duration.")

    return normalized_metadata


def build_activity_event(
    event,
    actor_id,
    data,
    metadata=None,
):
    """Build a validated Business activity event document."""

    _validate_event(event)

    normalized_actor = _validate_actor(actor_id)

    normalized_data = _validate_data(
        event,
        data,
    )

    _validate_actor_consistency(
        event,
        normalized_actor,
        normalized_data,
    )

    normalized_metadata = _validate_metadata(metadata)

    return {
        "event_id": str(uuid4()),
        "event": event,
        "category": EVENT_CATEGORIES[event],
        "service": SERVICE_NAME,
        "timestamp": _build_timestamp(),
        "actor_id": normalized_actor,
        "data": normalized_data,
        "metadata": normalized_metadata,
    }