import json

from rest_framework import serializers

from .activity_schema_validator import (
    InvalidActivityEventError,
    validate_activity_event,
)
from .activity_semantic_validator import validate_activity_semantics
from .activity_sensitive_data_validator import validate_sensitive_data


MAX_ACTIVITY_EVENT_SIZE = 8 * 1024
MAX_ACTIVITY_DATA_SIZE = 4 * 1024
MAX_ACTIVITY_METADATA_SIZE = 1024


class ActivityEventTooLargeError(Exception):
    """Raised when an activity event exceeds its size limits."""


def get_json_size(value):
    """Return the size of a JSON value in UTF-8 bytes."""

    return len(
        json.dumps(
            value,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    )


class ActivityEventSerializer(serializers.BaseSerializer):
    """Validate incoming activity history documents."""

    def to_internal_value(self, data):
        if not isinstance(data, dict):
            raise serializers.ValidationError(
                "The activity event must be a JSON object.",
                code="invalid_activity_event",
            )

        try:
            event_size = get_json_size(data)
            data_size = get_json_size(data.get("data", {}))
            metadata_size = get_json_size(
                data.get("metadata", {})
            )

        except (TypeError, ValueError, UnicodeError, RecursionError):
            raise serializers.ValidationError(
                "The activity event contains invalid JSON values.",
                code="invalid_activity_event",
            )

        if (
            event_size > MAX_ACTIVITY_EVENT_SIZE
            or data_size > MAX_ACTIVITY_DATA_SIZE
            or metadata_size > MAX_ACTIVITY_METADATA_SIZE
        ):
            raise ActivityEventTooLargeError(
                "The activity event exceeds the allowed size limits."
            )

        try:
            validated_document = validate_activity_event(data)

            validate_sensitive_data(validated_document)

            return validate_activity_semantics(
                validated_document
            )

        except InvalidActivityEventError as exc:
            raise serializers.ValidationError(
                str(exc),
                code="invalid_activity_event",
            ) from exc

    def to_representation(self, instance):
        return instance