from copy import deepcopy
from datetime import datetime, timezone
from uuid import UUID, uuid4

from bson import BSON, ObjectId
from bson.codec_options import CodecOptions
from bson.binary import UuidRepresentation

from django.test import SimpleTestCase

from documents.activity_bson_converter import (
    activity_document_to_bson,
    activity_document_to_json,
)


class ActivityBSONConversionTests(SimpleTestCase):
    """Test activity document conversion between JSON and BSON."""

    def setUp(self):
        self.user_id = str(uuid4())

        self.document = {
            "event_id": str(uuid4()),
            "event": "user_updated",
            "category": "user_activity",
            "service": "svc-identity",
            "timestamp": "2026-12-03T12:00:00.125Z",
            "actor_id": self.user_id,
            "data": {
                "user_id": self.user_id,
                "modified_fields": ["first_name"],
            },
            "metadata": {
                "correlation_id": str(uuid4()),
                "source_event_id": str(uuid4()),
                "duration_ms": 150,
            },
        }

    def test_root_uuid_conversion(self):
        result = activity_document_to_bson(self.document)

        self.assertIsInstance(result["event_id"], UUID)
        self.assertIsInstance(result["actor_id"], UUID)

        self.assertEqual(
            str(result["event_id"]),
            self.document["event_id"],
        )

        self.assertEqual(
            str(result["actor_id"]),
            self.document["actor_id"],
        )

    def test_data_uuid_conversion(self):
        result = activity_document_to_bson(self.document)

        self.assertIsInstance(
            result["data"]["user_id"],
            UUID,
        )

        self.assertEqual(
            str(result["data"]["user_id"]),
            self.user_id,
        )

    def test_all_data_uuid_fields(self):
        field_names = (
            "user_id",
            "role_id",
            "permission_id",
            "profile_id",
            "category_id",
            "food_id",
            "consumption_id",
            "request_id",
        )

        for field_name in field_names:
            with self.subTest(field=field_name):
                document = deepcopy(self.document)
                identifier = str(uuid4())

                document["data"] = {
                    field_name: identifier,
                }

                result = activity_document_to_bson(document)

                self.assertIsInstance(
                    result["data"][field_name],
                    UUID,
                )

                self.assertEqual(
                    str(result["data"][field_name]),
                    identifier,
                )

    def test_metadata_uuid_conversion(self):
        result = activity_document_to_bson(self.document)

        for field_name in (
            "correlation_id",
            "source_event_id",
        ):
            with self.subTest(field=field_name):
                self.assertIsInstance(
                    result["metadata"][field_name],
                    UUID,
                )

                self.assertEqual(
                    str(result["metadata"][field_name]),
                    self.document["metadata"][field_name],
                )

    def test_timestamp_conversion(self):
        result = activity_document_to_bson(self.document)

        expected_timestamp = datetime(
            2026, 12, 3,
            12, 0, 0, 125000,
            tzinfo=timezone.utc,
        )

        self.assertIsInstance(
            result["timestamp"],
            datetime,
        )

        self.assertEqual(
            result["timestamp"],
            expected_timestamp,
        )

        self.assertEqual(
            result["timestamp"].microsecond,
            125000,
        )

    def test_null_actor_is_preserved(self):
        document = deepcopy(self.document)

        document["event"] = "user_registered"
        document["actor_id"] = None
        document["data"] = {
            "user_id": self.user_id,
        }

        result = activity_document_to_bson(document)

        self.assertIsNone(result["actor_id"])

    def test_missing_metadata_is_normalized(self):
        document = deepcopy(self.document)
        del document["metadata"]

        result = activity_document_to_bson(document)

        self.assertEqual(result["metadata"], {})

    def test_conversation_id_remains_string(self):
        document = deepcopy(self.document)

        conversation_id = str(uuid4())

        document.update({
            "event": "conversation_memory_cleared",
            "category": "conversation_management",
            "service": "svc-ai",
            "actor_id": None,
            "data": {
                "conversation_id": conversation_id,
            },
        })

        result = activity_document_to_bson(document)

        self.assertIsInstance(
            result["data"]["conversation_id"],
            str,
        )

        self.assertEqual(
            result["data"]["conversation_id"],
            conversation_id,
        )

    def test_message_id_remains_string(self):
        document = deepcopy(self.document)

        message_id = "1796106240000-0"

        document.update({
            "event": "ai_processing_retried",
            "category": "worker_operations",
            "service": "svc-ai",
            "actor_id": None,
            "data": {
                "message_id": message_id,
                "attempt_number": 2,
            },
        })

        result = activity_document_to_bson(document)

        self.assertIsInstance(
            result["data"]["message_id"],
            str,
        )

        self.assertEqual(
            result["data"]["message_id"],
            message_id,
        )

    def test_integer_values_are_normalized(self):
        document = deepcopy(self.document)

        document.update({
            "event": "ai_processing_retried",
            "category": "worker_operations",
            "service": "svc-ai",
            "actor_id": None,
            "data": {
                "message_id": "1796106240000-0",
                "attempt_number": 2.0,
            },
        })

        document["metadata"]["duration_ms"] = 150.0

        result = activity_document_to_bson(document)

        self.assertIs(
            type(result["data"]["attempt_number"]),
            int,
        )

        self.assertIs(
            type(result["metadata"]["duration_ms"]),
            int,
        )

    def test_attempt_count_normalization(self):
        document = deepcopy(self.document)

        document.update({
            "event": "ai_message_dead_lettered",
            "category": "worker_operations",
            "service": "svc-ai",
            "actor_id": None,
            "data": {
                "message_id": "1796106240000-0",
                "attempt_count": 0.0,
                "error_code": "invalid_message",
            },
        })

        result = activity_document_to_bson(document)

        self.assertIs(
            type(result["data"]["attempt_count"]),
            int,
        )

        self.assertEqual(
            result["data"]["attempt_count"],
            0,
        )

    def test_array_values_are_preserved(self):
        result = activity_document_to_bson(self.document)

        self.assertEqual(
            result["data"]["modified_fields"],
            ["first_name"],
        )

    def test_boolean_values_are_preserved(self):
        document = deepcopy(self.document)

        document.update({
            "event": "llm_guardrail_triggered",
            "category": "conversation_management",
            "service": "svc-ai",
            "actor_id": None,
            "data": {
                "request_id": str(uuid4()),
                "guardrail_type": "out_of_scope",
                "model_called": False,
            },
        })

        result = activity_document_to_bson(document)

        self.assertIs(
            result["data"]["model_called"],
            False,
        )

    def test_original_document_is_not_modified(self):
        original_document = deepcopy(self.document)

        result = activity_document_to_bson(self.document)

        result["data"]["modified_fields"].append(
            "last_name"
        )

        self.assertEqual(
            self.document,
            original_document,
        )

    def test_object_id_serialization(self):
        document = activity_document_to_bson(
            self.document
        )

        object_id = ObjectId()
        document["_id"] = object_id

        result = activity_document_to_json(document)

        self.assertEqual(
            result["_id"],
            str(object_id),
        )

        self.assertIsInstance(
            document["_id"],
            ObjectId,
        )

    def test_naive_utc_datetime_serialization(self):
        document = activity_document_to_bson(
            self.document
        )

        document["timestamp"] = (
            document["timestamp"].replace(tzinfo=None)
        )

        result = activity_document_to_json(document)

        self.assertEqual(
            result["timestamp"],
            self.document["timestamp"],
        )

    def test_json_bson_json_round_trip(self):
        bson_document = activity_document_to_bson(
            self.document
        )

        result = activity_document_to_json(
            bson_document
        )

        self.assertEqual(
            result,
            self.document,
        )

    def test_real_bson_encoding_and_decoding(self):
        codec_options = CodecOptions(
            uuid_representation=UuidRepresentation.STANDARD,
        )

        bson_document = activity_document_to_bson(
            self.document
        )

        encoded_document = BSON.encode(
            bson_document,
            codec_options=codec_options,
        )

        decoded_document = BSON(
            encoded_document
        ).decode(
            codec_options=codec_options,
        )

        result = activity_document_to_json(
            decoded_document
        )

        self.assertEqual(
            result,
            self.document,
        )