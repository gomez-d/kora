from copy import deepcopy
from uuid import uuid4

from django.test import SimpleTestCase

from documents.activity_serializers import (
    ActivityEventSerializer,
    ActivityEventTooLargeError,
)


class ActivityValidationTests(SimpleTestCase):
    """Test structural, semantic and size validation."""

    def setUp(self):
        self.user_id = str(uuid4())

        self.document = {
            "event_id": str(uuid4()),
            "event": "user_updated",
            "category": "user_activity",
            "service": "svc-identity",
            "timestamp": "2026-12-03T12:00:00.000Z",
            "actor_id": self.user_id,
            "data": {
                "user_id": self.user_id,
                "modified_fields": ["first_name"],
            },
            "metadata": {},
        }

    def assert_invalid_document(self, document):
        serializer = ActivityEventSerializer(data=document)

        self.assertFalse(serializer.is_valid())

    def test_valid_activity_document(self):
        serializer = ActivityEventSerializer(
            data=self.document
        )

        self.assertTrue(
            serializer.is_valid(),
            serializer.errors,
        )

        self.assertEqual(
            serializer.validated_data,
            self.document,
        )

    def test_missing_required_field(self):
        document = deepcopy(self.document)
        del document["event_id"]

        self.assert_invalid_document(document)

    def test_invalid_event_identifier(self):
        document = deepcopy(self.document)
        document["event_id"] = "invalid-uuid"

        self.assert_invalid_document(document)

    def test_unknown_event(self):
        document = deepcopy(self.document)
        document["event"] = "unknown_event"

        self.assert_invalid_document(document)

    def test_invalid_category(self):
        document = deepcopy(self.document)
        document["category"] = "business_activity"

        self.assert_invalid_document(document)

    def test_invalid_service(self):
        document = deepcopy(self.document)
        document["service"] = "svc-business"

        self.assert_invalid_document(document)

    def test_invalid_timestamp(self):
        document = deepcopy(self.document)
        document["timestamp"] = "2026-02-30T12:00:00.000Z"

        self.assert_invalid_document(document)

    def test_non_utc_timestamp(self):
        document = deepcopy(self.document)
        document["timestamp"] = "2026-12-03T12:00:00-06:00"

        self.assert_invalid_document(document)

    def test_unknown_root_field(self):
        document = deepcopy(self.document)
        document["unexpected_field"] = "test"

        self.assert_invalid_document(document)

    def test_missing_event_context(self):
        document = deepcopy(self.document)
        del document["data"]["user_id"]

        self.assert_invalid_document(document)

    def test_sensitive_context_field(self):
        document = deepcopy(self.document)
        document["data"]["password"] = "synthetic-value"

        self.assert_invalid_document(document)

    def test_unknown_metadata_field(self):
        document = deepcopy(self.document)
        document["metadata"]["unexpected_field"] = "test"

        self.assert_invalid_document(document)

    def test_optional_metadata(self):
        document = deepcopy(self.document)
        del document["metadata"]

        serializer = ActivityEventSerializer(data=document)

        self.assertTrue(serializer.is_valid())

    def test_valid_metadata(self):
        document = deepcopy(self.document)
        document["metadata"] = {
            "correlation_id": str(uuid4()),
            "source_event_id": str(uuid4()),
            "duration_ms": 150,
        }

        serializer = ActivityEventSerializer(data=document)

        self.assertTrue(serializer.is_valid())

    def test_actor_user_mismatch(self):
        document = deepcopy(self.document)
        document["actor_id"] = str(uuid4())

        self.assert_invalid_document(document)

    def test_unauthorized_modified_field(self):
        document = deepcopy(self.document)
        document["data"]["modified_fields"] = ["password"]

        self.assert_invalid_document(document)

    def test_duplicate_modified_fields(self):
        document = deepcopy(self.document)
        document["data"]["modified_fields"] = [
            "first_name",
            "first_name",
        ]

        self.assert_invalid_document(document)

    def test_empty_modified_fields(self):
        document = deepcopy(self.document)
        document["data"]["modified_fields"] = []

        self.assert_invalid_document(document)

    def test_invalid_document_type(self):
        self.assert_invalid_document(["invalid-document"])

    def test_document_size_limit(self):
        document = deepcopy(self.document)
        document["unexpected_field"] = "a" * 8192

        serializer = ActivityEventSerializer(data=document)

        with self.assertRaises(ActivityEventTooLargeError):
            serializer.is_valid()

    def test_data_size_limit(self):
        document = deepcopy(self.document)
        document["data"]["unexpected_field"] = "a" * 4096

        serializer = ActivityEventSerializer(data=document)

        with self.assertRaises(ActivityEventTooLargeError):
            serializer.is_valid()

    def test_metadata_size_limit(self):
        document = deepcopy(self.document)
        document["metadata"]["unexpected_field"] = "a" * 1024

        serializer = ActivityEventSerializer(data=document)

        with self.assertRaises(ActivityEventTooLargeError):
            serializer.is_valid()