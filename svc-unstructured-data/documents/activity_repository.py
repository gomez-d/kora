from uuid import UUID

from pymongo import ASCENDING, DESCENDING, IndexModel
from pymongo.errors import DuplicateKeyError

from .database import activity_history_collection
from .activity_bson_converter import (
    activity_document_to_bson,
    activity_document_to_json,
)

# Index definitions for activity history persistence.
ACTIVITY_INDEXES = (
    IndexModel(
        [("event_id", ASCENDING)],
        name="uq_activity_event_id",
        unique=True,
    ),
    IndexModel(
        [("timestamp", DESCENDING)],
        name="idx_activity_timestamp",
    ),
    IndexModel(
        [
            ("service", ASCENDING),
            ("timestamp", DESCENDING),
        ],
        name="idx_activity_service_timestamp",
    ),
    IndexModel(
        [
            ("actor_id", ASCENDING),
            ("timestamp", DESCENDING),
        ],
        name="idx_activity_actor_timestamp",
    ),
)

class ActivityEventConflictError(Exception):
    """Raised when an event identifier exists with different content."""

class ActivityStorageUnavailableError(Exception):
    """Raised when activity persistence cannot be confirmed."""

def ensure_activity_indexes():
    """Ensure that the required activity history indexes exist."""

    return activity_history_collection.create_indexes(
        list(ACTIVITY_INDEXES)
    )

def find_activity_event_by_id(event_id):
    """Retrieve an activity document by its logical event identifier."""

    if not isinstance(event_id, UUID):
        event_id = UUID(event_id)

    document = activity_history_collection.find_one(
        {"event_id": event_id}
    )

    if document is None:
        return None

    return activity_document_to_json(document)

def _get_logical_content(document):
    """Return normalized logical content without the storage identifier."""

    logical_content = activity_document_to_json(document)

    # Exclude the MongoDB physical identifier.
    logical_content.pop("_id", None)

    return logical_content

def store_activity_event(document):
    """Store an activity event or return an identical existing event."""

    bson_document = activity_document_to_bson(document)

    # Ensure that the required indexes exist before insertion.
    ensure_activity_indexes()

    try:
        result = activity_history_collection.insert_one(
            bson_document
        )

    except DuplicateKeyError as exc:
        existing_document = find_activity_event_by_id(
            bson_document["event_id"]
        )

        if existing_document is None:
            raise ActivityStorageUnavailableError(
                "The existing activity event could not be retrieved."
            ) from exc

        incoming_content = _get_logical_content(
            bson_document
        )

        existing_content = _get_logical_content(
            existing_document
        )

        if incoming_content != existing_content:
            raise ActivityEventConflictError(
                "The event identifier already exists with different content."
            ) from exc

        return {
            "created": False,
            "document": existing_document,
        }

    if not result.acknowledged:
        raise ActivityStorageUnavailableError(
            "Activity event insertion was not acknowledged."
        )

    bson_document["_id"] = result.inserted_id

    return {
        "created": True,
        "document": activity_document_to_json(
            bson_document
        ),
    }

def list_activity_events(
    *,
    user_id=None,
    event=None,
    service=None,
    start_date=None,
    end_date=None,
    limit=20,
    offset=0,
):
    """Retrieve activity events using optional filters and pagination."""

    query = {}

    if user_id is not None:
        query["$or"] = [
            {"actor_id": user_id},
            {"data.user_id": user_id},
        ]

    if event is not None:
        query["event"] = event

    if service is not None:
        query["service"] = service

    timestamp_filter = {}

    if start_date is not None:
        timestamp_filter["$gte"] = start_date

    if end_date is not None:
        timestamp_filter["$lte"] = end_date

    if timestamp_filter:
        query["timestamp"] = timestamp_filter

    cursor = (
        activity_history_collection
        .find(query)
        .sort([
            ("timestamp", DESCENDING),
            ("_id", DESCENDING),
        ])
        .skip(offset)
        .limit(limit)
    )

    return [
        activity_document_to_json(document)
        for document in cursor
    ]