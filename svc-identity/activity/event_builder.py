"""Build activity event documents for the Identity microservice."""

from copy import deepcopy
from datetime import datetime, timezone
from uuid import UUID, uuid4

from .event_catalog import (
    SERVICE_NAME,
    EVENT_CATEGORIES,
    ALLOWED_EVENTS,
    USER_REGISTERED,
    USER_UPDATED,
    USER_DEACTIVATED,
    LOGIN_SUCCEEDED,
    ROLE_CREATED,
    ROLE_UPDATED,
    ROLE_DELETED,
    PERMISSION_CREATED,
    PERMISSION_UPDATED,
    PERMISSION_DELETED,
    USER_ROLE_ASSIGNED,
    USER_ROLE_REMOVED,
    ROLE_PERMISSION_ASSIGNED,
    ROLE_PERMISSION_REMOVED,
)


EVENT_DATA_FIELDS = {
    USER_REGISTERED: {"user_id"},
    USER_UPDATED: {"user_id", "modified_fields"},
    USER_DEACTIVATED: {"user_id"},
    LOGIN_SUCCEEDED: {"user_id"},

    ROLE_CREATED: {"role_id"},
    ROLE_UPDATED: {"role_id", "modified_fields"},
    ROLE_DELETED: {"role_id"},

    PERMISSION_CREATED: {"permission_id"},
    PERMISSION_UPDATED: {"permission_id", "modified_fields"},
    PERMISSION_DELETED: {"permission_id"},

    USER_ROLE_ASSIGNED: {"user_id", "role_id"},
    USER_ROLE_REMOVED: {"user_id", "role_id"},

    ROLE_PERMISSION_ASSIGNED: {"role_id", "permission_id"},
    ROLE_PERMISSION_REMOVED: {"role_id", "permission_id"},
}

UUID_DATA_FIELDS = frozenset({
    "user_id",
    "role_id",
    "permission_id",
})

ALLOWED_MODIFIED_FIELDS = {
    USER_UPDATED: frozenset({
        "email",
        "first_name",
        "last_name",
        "date_of_birth",
    }),
    ROLE_UPDATED: frozenset({
        "name",
        "description",
    }),
    PERMISSION_UPDATED: frozenset({
        "name",
        "resource",
        "action",
        "description",
    }),
}

ALLOWED_METADATA_FIELDS = frozenset({
    "correlation_id",
    "source_event_id",
    "duration_ms",
})

SELF_ACTOR_EVENTS = frozenset({
    USER_UPDATED,
    LOGIN_SUCCEEDED,
})


def _normalize_uuid(value):
    """Normalize a UUID to its canonical string representation."""

    try:
        return str(UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        raise ValueError("Invalid UUID identifier.") from None


def _utc_timestamp():
    """Generate a UTC timestamp with millisecond precision."""

    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def _validate_actor(event, actor_id):
    """Validate and normalize the event actor."""

    if event == USER_REGISTERED:
        if actor_id is not None:
            raise ValueError(
                "User registration must not contain an actor identifier."
            )

        return None

    if actor_id is None:
        raise ValueError("An actor identifier is required.")

    return _normalize_uuid(actor_id)


def _validate_modified_fields(event, modified_fields):
    """Validate the fields modified by an update operation."""

    if not isinstance(modified_fields, list):
        raise ValueError("Modified fields must be a list.")

    if not 1 <= len(modified_fields) <= 32:
        raise ValueError("Invalid number of modified fields.")

    if any(not isinstance(field, str) for field in modified_fields):
        raise ValueError("Modified field names must be strings.")

    if len(modified_fields) != len(set(modified_fields)):
        raise ValueError("Modified fields must be unique.")

    allowed_fields = ALLOWED_MODIFIED_FIELDS[event]

    if not set(modified_fields).issubset(allowed_fields):
        raise ValueError("Unauthorized modified fields.")

    return sorted(modified_fields)


def _validate_data(event, data):
    """Validate event-specific data and normalize identifiers."""

    if not isinstance(data, dict):
        raise ValueError("Activity event data must be an object.")

    required_fields = EVENT_DATA_FIELDS[event]

    if set(data) != required_fields:
        raise ValueError("Invalid activity event data fields.")

    normalized_data = deepcopy(data)

    for field in UUID_DATA_FIELDS.intersection(normalized_data):
        normalized_data[field] = _normalize_uuid(
            normalized_data[field]
        )

    if "modified_fields" in normalized_data:
        normalized_data["modified_fields"] = _validate_modified_fields(
            event,
            normalized_data["modified_fields"],
        )

    return normalized_data


def _validate_metadata(metadata):
    """Validate optional activity event metadata."""

    if metadata is None:
        return {}

    if not isinstance(metadata, dict):
        raise ValueError("Activity event metadata must be an object.")

    if not set(metadata).issubset(ALLOWED_METADATA_FIELDS):
        raise ValueError("Unauthorized activity metadata fields.")

    normalized_metadata = deepcopy(metadata)

    for field in ("correlation_id", "source_event_id"):
        if field in normalized_metadata:
            normalized_metadata[field] = _normalize_uuid(
                normalized_metadata[field]
            )

    if "duration_ms" in normalized_metadata:
        duration = normalized_metadata["duration_ms"]

        if type(duration) is not int:
            raise ValueError("Duration must be an integer.")

        if not 0 <= duration <= 9007199254740991:
            raise ValueError("Invalid activity event duration.")

    return normalized_metadata


def build_activity_event(
    event,
    actor_id,
    data,
    metadata=None,
):
    """Build an activity document using the authorized event catalog."""

    if not isinstance(event, str) or event not in ALLOWED_EVENTS:
        raise ValueError("Unauthorized activity event.")

    normalized_actor = _validate_actor(event, actor_id)
    normalized_data = _validate_data(event, data)
    normalized_metadata = _validate_metadata(metadata)

    if event in SELF_ACTOR_EVENTS:
        if normalized_actor != normalized_data["user_id"]:
            raise ValueError(
                "The event actor does not match the related user."
            )

    return {
        "event_id": str(uuid4()),
        "event": event,
        "category": EVENT_CATEGORIES[event],
        "service": SERVICE_NAME,
        "timestamp": _utc_timestamp(),
        "actor_id": normalized_actor,
        "data": normalized_data,
        "metadata": normalized_metadata,
    }