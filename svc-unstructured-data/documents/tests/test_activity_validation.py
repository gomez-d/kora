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

    def test_business_ai_request_actor_consistency(self):
        events = (
            "food_recognition_requested",
            "food_recognition_confirmed",
            "food_recognition_rejected",
            "llm_recommendation_requested",
        )

        for event in events:
            with self.subTest(event=event):
                document = deepcopy(self.document)

                document.update({
                    "event": event,
                    "category": "ai_request_activity",
                    "service": "svc-business",
                    "data": {
                        "user_id": self.user_id,
                        "request_id": str(uuid4()),
                    },
                })

                serializer = ActivityEventSerializer(
                    data=document
                )

                self.assertTrue(
                    serializer.is_valid(),
                    serializer.errors,
                )

                document["actor_id"] = str(uuid4())

                self.assert_invalid_document(document)

    def test_ai_processing_actor_consistency(self):
        events = {
            "food_recognition_started": {},
            "food_recognition_completed": {},
            "food_recognition_failed": {
                "error_code": "model_error",
            },
            "llm_recommendation_started": {},
            "llm_recommendation_completed": {},
            "llm_recommendation_failed": {
                "error_code": "llm_service_error",
            },
        }

        for event, extra_data in events.items():
            with self.subTest(event=event):
                document = deepcopy(self.document)

                document.update({
                    "event": event,
                    "category": "ai_processing",
                    "service": "svc-ai",
                    "data": {
                        "user_id": self.user_id,
                        "request_id": str(uuid4()),
                        "processing_mode": "sync",
                        **extra_data,
                    },
                })

                serializer = ActivityEventSerializer(
                    data=document
                )

                self.assertTrue(
                    serializer.is_valid(),
                    serializer.errors,
                )

                document["actor_id"] = str(uuid4())

                self.assert_invalid_document(document)

                # Asynchronous processing by the system.
                document["actor_id"] = None
                document["data"]["processing_mode"] = "async"

                serializer = ActivityEventSerializer(
                    data=document
                )

                self.assertTrue(
                    serializer.is_valid(),
                    serializer.errors,
                )

    def test_conversation_memory_actor_consistency(self):
        document = deepcopy(self.document)

        document.update({
            "event": "conversation_memory_cleared",
            "category": "conversation_management",
            "service": "svc-ai",
            "data": {
                "user_id": self.user_id,
                "conversation_id": str(uuid4()),
            },
        })

        serializer = ActivityEventSerializer(
            data=document
        )

        self.assertTrue(
            serializer.is_valid(),
            serializer.errors,
        )

        document["actor_id"] = str(uuid4())

        self.assert_invalid_document(document)

        document["actor_id"] = None

        serializer = ActivityEventSerializer(
            data=document
        )

        self.assertTrue(
            serializer.is_valid(),
            serializer.errors,
        )

    def test_unauthorized_modified_field(self):
        document = deepcopy(self.document)
        document["data"]["modified_fields"] = ["password"]

        self.assert_invalid_document(document)

    def test_valid_nutritional_profile_modified_fields(self):
        document = deepcopy(self.document)

        document.update({
            "event": "nutritional_profile_updated",
            "category": "business_activity",
            "service": "svc-business",
            "data": {
                "user_id": self.user_id,
                "profile_id": str(uuid4()),
                "modified_fields": [
                    "sex",
                    "weight",
                    "height",
                    "activity_level",
                ],
            },
        })

        serializer = ActivityEventSerializer(
            data=document
        )

        self.assertTrue(
            serializer.is_valid(),
            serializer.errors,
        )

        self.assertEqual(
            serializer.validated_data,
            document,
        )

    def test_nutritional_profile_rejects_date_of_birth(self):
        document = deepcopy(self.document)

        document.update({
            "event": "nutritional_profile_updated",
            "category": "business_activity",
            "service": "svc-business",
            "data": {
                "user_id": self.user_id,
                "profile_id": str(uuid4()),
                "modified_fields": [
                    "date_of_birth",
                ],
            },
        })

        self.assert_invalid_document(document)

    def test_user_updated_accepts_date_of_birth(self):
        document = deepcopy(self.document)

        document["data"]["modified_fields"] = [
            "date_of_birth",
        ]

        serializer = ActivityEventSerializer(
            data=document
        )

        self.assertTrue(
            serializer.is_valid(),
            serializer.errors,
        )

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