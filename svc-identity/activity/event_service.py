"""Coordinate activity event generation and delivery for Identity."""

import logging

from django.db import transaction

from activity.event_builder import build_activity_event
from clients.activity_event_client import send_activity_event


logger = logging.getLogger(__name__)


def _recording_failure(error):
    """Return a controlled activity recording failure."""

    logger.warning(
        "Identity activity recording failed. Error: %s.",
        error,
    )

    return {
        "success": False,
        "error": error,
    }


def _deliver_activity_event(document):
    """Deliver an activity event without interrupting the main operation."""

    try:
        return send_activity_event(document)

    except Exception:
        return _recording_failure("unexpected_delivery_error")


def record_activity_event(
    event,
    actor_id,
    data,
    metadata=None,
    *,
    after_commit=False,
):
    """Build and deliver an activity event using best-effort delivery."""

    try:
        document = build_activity_event(
            event=event,
            actor_id=actor_id,
            data=data,
            metadata=metadata,
        )

    except (ValueError, TypeError):
        return _recording_failure("invalid_activity_event")

    except Exception:
        return _recording_failure("unexpected_builder_error")

    if not after_commit:
        return _deliver_activity_event(document)

    try:
        # Deliver immediately when no transaction is active.
        if not transaction.get_connection().in_atomic_block:
            return _deliver_activity_event(document)

        # Deliver only after the active transaction is committed.
        transaction.on_commit(
            lambda: _deliver_activity_event(document),
            robust=True,
        )

        return {
            "success": True,
            "code": "activity_event_scheduled",
            "event_id": document["event_id"],
        }

    except Exception:
        return _recording_failure("activity_scheduling_error")