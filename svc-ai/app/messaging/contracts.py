from datetime import datetime


AI_PROCESSING_REQUESTED = "ai.processing.requested"
AI_PROCESSING_COMPLETED = "ai.processing.completed"
AI_PROCESSING_FAILED = "ai.processing.failed"

AI_REQUESTS_STREAM = "ai:requests"
AI_RESULTS_STREAM = "ai:results"
AI_DEAD_LETTER_STREAM = "ai:requests:dead-letter"

SUPPORTED_EVENT_TYPES = {
    AI_PROCESSING_REQUESTED,
}


def validate_event(event):
    if not isinstance(event, dict):
        raise ValueError("Event must be a dictionary.")

    required_fields = {
        "event_id",
        "event_type",
        "timestamp",
        "data",
    }

    if not required_fields.issubset(event):
        raise ValueError("Event is missing required fields.")

    for field in ("event_id", "event_type", "timestamp"):
        if not isinstance(event[field], str) or not event[field].strip():
            raise ValueError(f"Invalid event field: {field}.")

    if event["event_type"] not in SUPPORTED_EVENT_TYPES:
        raise ValueError("Unsupported event type.")

    try:
        datetime.fromisoformat(
            event["timestamp"].replace("Z", "+00:00")
        )
    except ValueError as exc:
        raise ValueError("Invalid event timestamp.") from exc

    data = event["data"]

    if not isinstance(data, dict):
        raise ValueError("Event data must be a dictionary.")

    required_data = {
        "request_id",
        "operation",
        "payload",
    }

    if not required_data.issubset(data):
        raise ValueError("Event data is missing required fields.")

    for field in ("request_id", "operation"):
        if not isinstance(data[field], str) or not data[field].strip():
            raise ValueError(f"Invalid event data field: {field}.")

    if "user_id" in data:
        if not isinstance(data["user_id"], str) or not data["user_id"].strip():
            raise ValueError("Invalid user_id.")

    if not isinstance(data["payload"], dict):
        raise ValueError("Processing request requires a payload.")

    return True
