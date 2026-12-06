"""Build and validate activity events produced by the AI service."""

import re

from copy import deepcopy
from datetime import datetime, timezone
from uuid import UUID, uuid4

from app.activity.event_catalog import (
    SERVICE_NAME,
    ALLOWED_EVENTS,
    EVENT_CATEGORIES,
    FOOD_RECOGNITION_STARTED,
    FOOD_RECOGNITION_COMPLETED,
    FOOD_RECOGNITION_FAILED,
    LLM_RECOMMENDATION_STARTED,
    LLM_RECOMMENDATION_COMPLETED,
    LLM_RECOMMENDATION_FAILED,
    CONVERSATION_MEMORY_CLEARED,
    LLM_GUARDRAIL_TRIGGERED,
    AI_PROCESSING_RETRIED,
    AI_MESSAGE_DEAD_LETTERED,
)


# Required and optional fields for AI processing events.

PROCESSING_REQUIRED_FIELDS = frozenset({
    "request_id",
    "processing_mode",
})

PROCESSING_OPTIONAL_FIELDS = frozenset({
    "user_id",
})


# Required data fields by event.

EVENT_REQUIRED_FIELDS = {
    FOOD_RECOGNITION_STARTED: PROCESSING_REQUIRED_FIELDS,

    FOOD_RECOGNITION_COMPLETED: PROCESSING_REQUIRED_FIELDS,

    FOOD_RECOGNITION_FAILED: (
        PROCESSING_REQUIRED_FIELDS | {"error_code"}
    ),

    LLM_RECOMMENDATION_STARTED: PROCESSING_REQUIRED_FIELDS,

    LLM_RECOMMENDATION_COMPLETED: PROCESSING_REQUIRED_FIELDS,

    LLM_RECOMMENDATION_FAILED: (
        PROCESSING_REQUIRED_FIELDS | {"error_code"}
    ),

    CONVERSATION_MEMORY_CLEARED: frozenset({
        "conversation_id",
    }),

    LLM_GUARDRAIL_TRIGGERED: frozenset({
        "request_id",
        "guardrail_type",
        "model_called",
    }),

    AI_PROCESSING_RETRIED: frozenset({
        "message_id",
        "attempt_number",
    }),

    AI_MESSAGE_DEAD_LETTERED: frozenset({
        "message_id",
        "attempt_count",
        "error_code",
    }),
}


# Optional data fields by event.

EVENT_OPTIONAL_FIELDS = {
    FOOD_RECOGNITION_STARTED: PROCESSING_OPTIONAL_FIELDS,
    FOOD_RECOGNITION_COMPLETED: PROCESSING_OPTIONAL_FIELDS,
    FOOD_RECOGNITION_FAILED: PROCESSING_OPTIONAL_FIELDS,

    LLM_RECOMMENDATION_STARTED: PROCESSING_OPTIONAL_FIELDS,
    LLM_RECOMMENDATION_COMPLETED: PROCESSING_OPTIONAL_FIELDS,
    LLM_RECOMMENDATION_FAILED: PROCESSING_OPTIONAL_FIELDS,

    CONVERSATION_MEMORY_CLEARED: frozenset({
        "user_id",
    }),

    AI_PROCESSING_RETRIED: frozenset({
        "request_id",
    }),
}


# Event groups.

PROCESSING_EVENTS = frozenset({
    FOOD_RECOGNITION_STARTED,
    FOOD_RECOGNITION_COMPLETED,
    FOOD_RECOGNITION_FAILED,
    LLM_RECOMMENDATION_STARTED,
    LLM_RECOMMENDATION_COMPLETED,
    LLM_RECOMMENDATION_FAILED,
})

WORKER_EVENTS = frozenset({
    AI_PROCESSING_RETRIED,
    AI_MESSAGE_DEAD_LETTERED,
})


# Authorized processing modes.

ALLOWED_PROCESSING_MODES = frozenset({
    "sync",
    "async",
})


# Authorized error codes by event.

ALLOWED_ERROR_CODES = {
    FOOD_RECOGNITION_FAILED: frozenset({
        "missing_image_reference",
        "image_load_failed",
        "model_error",
        "unexpected_error",
    }),

    LLM_RECOMMENDATION_FAILED: frozenset({
        "missing_prompt",
        "llm_service_error",
        "llm_error",
        "unexpected_error",
    }),

    AI_MESSAGE_DEAD_LETTERED: frozenset({
        "invalid_message",
        "max_attempts_exceeded",
        "processing_error",
    }),
}


# Authorized guardrail types.

ALLOWED_GUARDRAIL_TYPES = frozenset({
    "medical_diagnosis_redirect",
    "out_of_scope",
})


# Identifier fields.

UUID_DATA_FIELDS = frozenset({
    "request_id",
    "user_id",
})

UUID_METADATA_FIELDS = frozenset({
    "correlation_id",
    "source_event_id",
})


# Authorized metadata fields.

ALLOWED_METADATA_FIELDS = frozenset({
    "correlation_id",
    "source_event_id",
    "duration_ms",
})


# Validation limits.

MAX_SAFE_INTEGER = 9007199254740991
MAX_ATTEMPT_NUMBER = 2147483647

MAX_CONVERSATION_ID_LENGTH = 128
MAX_MESSAGE_ID_LENGTH = 64

CONVERSATION_ID_PATTERN = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9_-]*$"
)

MESSAGE_ID_PATTERN = re.compile(
    r"^[0-9]+-[0-9]+$"
)


def _normalize_uuid(value, field_name):
    """Normalize a UUID value to its canonical string format."""

    try:
        return str(UUID(str(value)))

    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError(
            f"{field_name} must be a valid UUID."
        ) from exc


def _build_timestamp():
    """Generate a UTC timestamp with millisecond precision."""

    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def _validate_integer(value, field_name, minimum, maximum):
    """Validate an integer without accepting boolean values."""

    if type(value) is not int:
        raise ValueError(
            f"{field_name} must be an integer."
        )

    if not minimum <= value <= maximum:
        raise ValueError(
            f"{field_name} must be between "
            f"{minimum} and {maximum}."
        )

    return value


def _validate_conversation_id(value):
    """Validate a conversation identifier."""

    if (
        not isinstance(value, str)
        or not value
        or len(value) > MAX_CONVERSATION_ID_LENGTH
        or CONVERSATION_ID_PATTERN.fullmatch(value) is None
    ):
        raise ValueError(
            "conversation_id has an invalid format."
        )

    return value


def _validate_message_id(value):
    """Validate a Redis Streams message identifier."""

    if (
        not isinstance(value, str)
        or not value
        or len(value) > MAX_MESSAGE_ID_LENGTH
        or MESSAGE_ID_PATTERN.fullmatch(value) is None
    ):
        raise ValueError(
            "message_id has an invalid format."
        )

    return value


def _validate_data_fields(event, data):
    """Validate required and optional event data fields."""

    if not isinstance(data, dict):
        raise ValueError(
            "Event data must be an object."
        )

    required_fields = EVENT_REQUIRED_FIELDS[event]

    optional_fields = EVENT_OPTIONAL_FIELDS.get(
        event,
        frozenset(),
    )

    allowed_fields = required_fields | optional_fields

    provided_fields = set(data)

    missing_fields = required_fields - provided_fields

    if missing_fields:
        raise ValueError(
            "Required activity data fields are missing."
        )

    unexpected_fields = provided_fields - allowed_fields

    if unexpected_fields:
        raise ValueError(
            "Activity data contains unauthorized fields."
        )


def _normalize_data(event, data):
    """Normalize and validate event-specific data."""

    _validate_data_fields(event, data)

    normalized_data = deepcopy(data)

    # Normalize UUID identifiers.

    for field in UUID_DATA_FIELDS:
        if field in normalized_data:
            normalized_data[field] = _normalize_uuid(
                normalized_data[field],
                field,
            )

    # Validate AI processing mode.

    if event in PROCESSING_EVENTS:
        processing_mode = normalized_data["processing_mode"]

        if (
            not isinstance(processing_mode, str)
            or processing_mode not in ALLOWED_PROCESSING_MODES
        ):
            raise ValueError(
                "processing_mode must be 'sync' or 'async'."
            )

    # Validate event-specific error codes.

    if event in ALLOWED_ERROR_CODES:
        error_code = normalized_data["error_code"]

        if (
            not isinstance(error_code, str)
            or error_code not in ALLOWED_ERROR_CODES[event]
        ):
            raise ValueError(
                "error_code is not authorized for this event."
            )

    # Validate conversation management data.

    if event == CONVERSATION_MEMORY_CLEARED:
        normalized_data["conversation_id"] = (
            _validate_conversation_id(
                normalized_data["conversation_id"]
            )
        )

    if event == LLM_GUARDRAIL_TRIGGERED:
        guardrail_type = normalized_data["guardrail_type"]

        if (
            not isinstance(guardrail_type, str)
            or guardrail_type not in ALLOWED_GUARDRAIL_TYPES
        ):
            raise ValueError(
                "guardrail_type is not authorized."
            )

        if normalized_data["model_called"] is not False:
            raise ValueError(
                "model_called must be false for guardrail events."
            )

    # Validate worker operation data.

    if event in WORKER_EVENTS:
        normalized_data["message_id"] = _validate_message_id(
            normalized_data["message_id"]
        )

    if event == AI_PROCESSING_RETRIED:
        normalized_data["attempt_number"] = (
            _validate_integer(
                normalized_data["attempt_number"],
                "attempt_number",
                2,
                MAX_ATTEMPT_NUMBER,
            )
        )

    if event == AI_MESSAGE_DEAD_LETTERED:
        normalized_data["attempt_count"] = (
            _validate_integer(
                normalized_data["attempt_count"],
                "attempt_count",
                0,
                MAX_ATTEMPT_NUMBER,
            )
        )

    return normalized_data


def _normalize_actor(event, actor_id, data):
    """Normalize the actor and validate event identity rules."""

    normalized_actor = (
        None
        if actor_id is None
        else _normalize_uuid(actor_id, "actor_id")
    )

    # Worker operations are performed by the system.

    if event in WORKER_EVENTS:
        if normalized_actor is not None:
            raise ValueError(
                "Worker activity events require a null actor_id."
            )

    # Asynchronous processing is performed by the worker.

    if event in PROCESSING_EVENTS:
        if (
            data["processing_mode"] == "async"
            and normalized_actor is not None
        ):
            raise ValueError(
                "Asynchronous processing requires a null actor_id."
            )

    # Preserve identity consistency when both identifiers exist.

    related_user_id = data.get("user_id")

    if (
        normalized_actor is not None
        and related_user_id is not None
        and normalized_actor != related_user_id
    ):
        raise ValueError(
            "actor_id must match the related user_id."
        )

    return normalized_actor


def _normalize_metadata(metadata):
    """Normalize and validate optional activity metadata."""

    if metadata is None:
        return {}

    if not isinstance(metadata, dict):
        raise ValueError(
            "Event metadata must be an object."
        )

    if set(metadata) - ALLOWED_METADATA_FIELDS:
        raise ValueError(
            "Activity metadata contains unauthorized fields."
        )

    normalized_metadata = deepcopy(metadata)

    for field in UUID_METADATA_FIELDS:
        if field in normalized_metadata:
            normalized_metadata[field] = _normalize_uuid(
                normalized_metadata[field],
                field,
            )

    if "duration_ms" in normalized_metadata:
        normalized_metadata["duration_ms"] = (
            _validate_integer(
                normalized_metadata["duration_ms"],
                "duration_ms",
                0,
                MAX_SAFE_INTEGER,
            )
        )

    return normalized_metadata


def build_activity_event(
    event,
    actor_id,
    data,
    metadata=None,
):
    """
    Build a normalized activity event produced by the AI service.

    Only authorized events, fields and values are accepted.
    """

    if (
        not isinstance(event, str)
        or event not in ALLOWED_EVENTS
    ):
        raise ValueError(
            "Activity event is not authorized for the AI service."
        )

    normalized_data = _normalize_data(
        event,
        data,
    )

    normalized_actor = _normalize_actor(
        event,
        actor_id,
        normalized_data,
    )

    normalized_metadata = _normalize_metadata(
        metadata
    )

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