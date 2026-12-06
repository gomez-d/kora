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

class ActivityQuerySerializer(serializers.Serializer):
    """Validate activity history query parameters."""

    user_id = serializers.UUIDField(
        required=False,
    )

    event = serializers.RegexField(
        regex=r"^[a-z][a-z0-9_]*\Z",
        max_length=100,
        required=False,
    )

    service = serializers.ChoiceField(
        choices=(
            "svc-identity",
            "svc-business",
            "svc-ai",
        ),
        required=False,
    )

    start_date = serializers.DateTimeField(
        required=False,
    )

    end_date = serializers.DateTimeField(
        required=False,
    )

    limit = serializers.IntegerField(
        min_value=1,
        max_value=100,
        default=20,
        required=False,
    )

    offset = serializers.IntegerField(
        min_value=0,
        max_value=10000,
        default=0,
        required=False,
    )

    def validate(self, attrs):
        """Validate query parameter consistency."""

        unknown_fields = (
            set(self.initial_data) - set(self.fields)
        )

        if unknown_fields:
            raise serializers.ValidationError(
                "Unsupported query parameters."
            )

        start_date = attrs.get("start_date")
        end_date = attrs.get("end_date")

        if (
            start_date is not None
            and end_date is not None
            and start_date > end_date
        ):
            raise serializers.ValidationError(
                "The start date must not exceed the end date."
            )

        return attrs