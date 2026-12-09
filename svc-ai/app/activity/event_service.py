"""Service for recording activity events produced by the AI service."""

import logging

from app.activity.event_builder import build_activity_event
from app.clients.activity_event_client import send_activity_event


logger = logging.getLogger(__name__)


def _recording_failure(error):
    """Build a standardized activity recording failure."""

    logger.warning(
        "AI activity event recording failed: %s.",
        error,
    )

    return {
        "success": False,
        "error": error,
        "status_code": None,
    }


def _deliver_activity_event(document):
    """Deliver an activity event without interrupting AI operations."""

    try:
        return send_activity_event(document)

    except Exception:
        return _recording_failure(
            "unexpected_delivery_error"
        )


def record_activity_event(
    event,
    actor_id,
    data,
    metadata=None,
):
    """
    Build and deliver an AI activity event.

    Activity recording is a best-effort operation and must not
    interrupt the primary AI processing or worker operation.
    """

    try:
        document = build_activity_event(
            event=event,
            actor_id=actor_id,
            data=data,
            metadata=metadata,
        )

    except (ValueError, TypeError):
        return _recording_failure(
            "invalid_activity_event"
        )

    except Exception:
        return _recording_failure(
            "unexpected_builder_error"
        )

    return _deliver_activity_event(document)