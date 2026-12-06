from copy import deepcopy
from datetime import datetime
from unittest.mock import Mock, patch
from uuid import UUID, uuid4

from bson import ObjectId

from django.test import SimpleTestCase

from pymongo.errors import (
    DuplicateKeyError,
    ServerSelectionTimeoutError,
    OperationFailure,
)

from documents.activity_bson_converter import (
    activity_document_to_bson,
)

from documents.activity_repository import (
    ACTIVITY_INDEXES,
    ActivityEventConflictError,
    ActivityStorageUnavailableError,
    ensure_activity_indexes,
    find_activity_event_by_id,
    store_activity_event,
)


class ActivityPersistenceTests(SimpleTestCase):
    """Test activity history persistence and idempotency."""

    def setUp(self):
        self.user_id = str(uuid4())
        self.object_id = ObjectId()

        self.document = {
            "event_id": str(uuid4()),
            "event": "user_registered",
            "category": "user_activity",
            "service": "svc-identity",
            "timestamp": "2026-12-03T12:00:00.125Z",
            "actor_id": None,
            "data": {
                "user_id": self.user_id,
            },
            "metadata": {},
        }

        # Replace the real MongoDB collection with a mock.
        self.collection_patcher = patch(
            "documents.activity_repository."
            "activity_history_collection"
        )

        self.collection = self.collection_patcher.start()

        self.addCleanup(
            self.collection_patcher.stop
        )

        self.collection.create_indexes.return_value = [
            index.document["name"]
            for index in ACTIVITY_INDEXES
        ]

        self.collection.insert_one.return_value = Mock(
            acknowledged=True,
            inserted_id=self.object_id,
        )

    def get_existing_document(self, document=None):
        """Build a synthetic stored MongoDB document."""

        if document is None:
            document = self.document

        stored_document = activity_document_to_bson(
            document
        )

        stored_document["_id"] = self.object_id

        return stored_document

    def simulate_duplicate(self, existing_document):
        """Simulate a duplicate event identifier."""

        self.collection.insert_one.side_effect = (
            DuplicateKeyError("Synthetic duplicate key.")
        )

        self.collection.find_one.return_value = (
            existing_document
        )

    def test_required_indexes_are_defined(self):
        self.assertEqual(
            len(ACTIVITY_INDEXES),
            4,
        )

        indexes = {
            index.document["name"]: index.document
            for index in ACTIVITY_INDEXES
        }

        self.assertIn(
            "uq_activity_event_id",
            indexes,
        )

        self.assertIn(
            "idx_activity_timestamp",
            indexes,
        )

        self.assertIn(
            "idx_activity_service_timestamp",
            indexes,
        )

        self.assertIn(
            "idx_activity_actor_timestamp",
            indexes,
        )

    def test_event_id_index_is_unique(self):
        index = next(
            index.document
            for index in ACTIVITY_INDEXES
            if index.document["name"]
            == "uq_activity_event_id"
        )

        self.assertTrue(index["unique"])

        self.assertEqual(
            dict(index["key"]),
            {"event_id": 1},
        )

    def test_index_creation(self):
        result = ensure_activity_indexes()

        self.collection.create_indexes.assert_called_once_with(
            list(ACTIVITY_INDEXES)
        )

        self.assertEqual(
            len(result),
            4,
        )

    def test_successful_event_insertion(self):
        result = store_activity_event(
            self.document
        )

        self.assertTrue(result["created"])

        self.assertEqual(
            result["document"]["_id"],
            str(self.object_id),
        )

        self.assertEqual(
            result["document"]["event_id"],
            self.document["event_id"],
        )

        self.collection.insert_one.assert_called_once()

    def test_indexes_are_ensured_before_insertion(self):
        store_activity_event(self.document)

        method_names = [
            call[0]
            for call in self.collection.method_calls
        ]

        self.assertEqual(
            method_names,
            ["create_indexes", "insert_one"],
        )

    def test_document_is_inserted_with_bson_types(self):
        store_activity_event(self.document)

        inserted_document = (
            self.collection.insert_one.call_args.args[0]
        )

        self.assertIsInstance(
            inserted_document["event_id"],
            UUID,
        )

        self.assertIsInstance(
            inserted_document["timestamp"],
            datetime,
        )

        self.assertIsInstance(
            inserted_document["data"]["user_id"],
            UUID,
        )

        self.assertIsNone(
            inserted_document["actor_id"]
        )

        self.assertEqual(
            inserted_document["service"],
            "svc-identity",
        )

    def test_original_document_is_not_modified(self):
        original_document = deepcopy(
            self.document
        )

        store_activity_event(self.document)

        self.assertEqual(
            self.document,
            original_document,
        )

    def test_find_existing_event(self):
        self.collection.find_one.return_value = (
            self.get_existing_document()
        )

        result = find_activity_event_by_id(
            self.document["event_id"]
        )

        self.collection.find_one.assert_called_once_with(
            {
                "event_id": UUID(
                    self.document["event_id"]
                ),
            }
        )

        self.assertEqual(
            result["_id"],
            str(self.object_id),
        )

        self.assertEqual(
            result["event_id"],
            self.document["event_id"],
        )

        self.assertEqual(
            result["timestamp"],
            self.document["timestamp"],
        )

    def test_find_nonexistent_event(self):
        self.collection.find_one.return_value = None

        result = find_activity_event_by_id(
            str(uuid4())
        )

        self.assertIsNone(result)

    def test_find_event_using_uuid_object(self):
        event_id = UUID(
            self.document["event_id"]
        )

        self.collection.find_one.return_value = (
            self.get_existing_document()
        )

        result = find_activity_event_by_id(event_id)

        self.collection.find_one.assert_called_once_with(
            {"event_id": event_id}
        )

        self.assertEqual(
            result["event_id"],
            str(event_id),
        )

    def test_identical_duplicate_is_idempotent(self):
        self.simulate_duplicate(
            self.get_existing_document()
        )

        result = store_activity_event(
            self.document
        )

        self.assertFalse(result["created"])

        self.assertEqual(
            result["document"]["_id"],
            str(self.object_id),
        )

        self.assertEqual(
            result["document"]["event_id"],
            self.document["event_id"],
        )

        self.collection.insert_one.assert_called_once()
        self.collection.find_one.assert_called_once()

        self.collection.update_one.assert_not_called()
        self.collection.replace_one.assert_not_called()

    def test_omitted_metadata_is_idempotent(self):
        self.simulate_duplicate(
            self.get_existing_document()
        )

        document = deepcopy(self.document)

        del document["metadata"]

        result = store_activity_event(document)

        self.assertFalse(result["created"])

        self.assertEqual(
            result["document"]["metadata"],
            {},
        )

    def test_duplicate_with_different_data_is_rejected(self):
        existing_document = (
            self.get_existing_document()
        )

        existing_document["data"]["user_id"] = (
            uuid4()
        )

        self.simulate_duplicate(
            existing_document
        )

        with self.assertRaises(
            ActivityEventConflictError
        ):
            store_activity_event(self.document)

        self.collection.update_one.assert_not_called()
        self.collection.replace_one.assert_not_called()

    def test_duplicate_with_different_timestamp_is_rejected(
        self
    ):
        document = deepcopy(self.document)

        document["timestamp"] = (
            "2026-12-03T13:00:00.125Z"
        )

        self.simulate_duplicate(
            self.get_existing_document(document)
        )

        with self.assertRaises(
            ActivityEventConflictError
        ):
            store_activity_event(self.document)

    def test_duplicate_with_different_metadata_is_rejected(
        self
    ):
        document = deepcopy(self.document)

        document["metadata"] = {
            "duration_ms": 100,
        }

        self.simulate_duplicate(
            self.get_existing_document(document)
        )

        with self.assertRaises(
            ActivityEventConflictError
        ):
            store_activity_event(self.document)

    def test_duplicate_without_existing_document(self):
        self.simulate_duplicate(None)

        with self.assertRaises(
            ActivityStorageUnavailableError
        ):
            store_activity_event(self.document)

    def test_unacknowledged_insertion_is_rejected(self):
        self.collection.insert_one.return_value = Mock(
            acknowledged=False,
        )

        with self.assertRaises(
            ActivityStorageUnavailableError
        ):
            store_activity_event(self.document)

    def test_connection_error_is_propagated(self):
        self.collection.insert_one.side_effect = (
            ServerSelectionTimeoutError(
                "Synthetic connection error."
            )
        )

        with self.assertRaises(
            ServerSelectionTimeoutError
        ):
            store_activity_event(self.document)

    def test_index_creation_failure_prevents_insertion(
        self
    ):
        self.collection.create_indexes.side_effect = (
            OperationFailure(
                "Synthetic index creation failure."
            )
        )

        with self.assertRaises(OperationFailure):
            store_activity_event(self.document)

        self.collection.insert_one.assert_not_called()

    def test_duplicate_lookup_failure_is_propagated(self):
        self.collection.insert_one.side_effect = (
            DuplicateKeyError(
                "Synthetic duplicate key."
            )
        )

        self.collection.find_one.side_effect = (
            ServerSelectionTimeoutError(
                "Synthetic lookup failure."
            )
        )

        with self.assertRaises(
            ServerSelectionTimeoutError
        ):
            store_activity_event(self.document)