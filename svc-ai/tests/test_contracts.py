
import pytest

from app.messaging.contracts import (
    AI_PROCESSING_REQUESTED,
    validate_event,
)


def build_valid_event():
    return {
        "event_id": "event-001",
        "event_type": AI_PROCESSING_REQUESTED,
        "timestamp": "2026-11-28T18:00:00Z",
        "data": {
            "request_id": "request-001",
            "user_id": "user-001",
            "operation": "food_recognition",
            "payload": {
                "image_reference": "storage://images/test.jpg",
            },
        },
    }


def test_valid_event_is_accepted():
    event = build_valid_event()

    assert validate_event(event) is True


def test_non_dictionary_event_is_rejected():
    with pytest.raises(ValueError):
        validate_event("invalid-event")


def test_missing_required_fields_are_rejected():
    event = build_valid_event()
    del event["event_id"]

    with pytest.raises(ValueError):
        validate_event(event)


def test_empty_event_fields_are_rejected():
    event = build_valid_event()
    event["event_id"] = ""

    with pytest.raises(ValueError):
        validate_event(event)


def test_unsupported_event_type_is_rejected():
    event = build_valid_event()
    event["event_type"] = "unsupported.event"

    with pytest.raises(ValueError):
        validate_event(event)


def test_invalid_timestamp_is_rejected():
    event = build_valid_event()
    event["timestamp"] = "invalid-timestamp"

    with pytest.raises(ValueError):
        validate_event(event)


def test_event_data_must_be_dictionary():
    event = build_valid_event()
    event["data"] = []

    with pytest.raises(ValueError):
        validate_event(event)


def test_missing_data_fields_are_rejected():
    event = build_valid_event()
    del event["data"]["request_id"]

    with pytest.raises(ValueError):
        validate_event(event)


def test_invalid_user_id_is_rejected():
    event = build_valid_event()
    event["data"]["user_id"] = ""

    with pytest.raises(ValueError):
        validate_event(event)


def test_payload_must_be_dictionary():
    event = build_valid_event()
    event["data"]["payload"] = "invalid-payload"

    with pytest.raises(ValueError):
        validate_event(event)
