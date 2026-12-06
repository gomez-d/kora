from copy import deepcopy
from unittest.mock import patch
from uuid import uuid4

from bson import ObjectId

from django.test import SimpleTestCase, override_settings

from pymongo.errors import (
    ServerSelectionTimeoutError,
    OperationFailure,
)

from rest_framework import status
from rest_framework.test import APIClient

from documents.activity_repository import (
    ActivityEventConflictError,
    ActivityStorageUnavailableError,
)


TEST_ACTIVITY_SERVICE_TOKENS = {
    "svc-identity": "a" * 64,
    "svc-business": "b" * 64,
    "svc-ai": "c" * 64,
}


@override_settings(
    ACTIVITY_SERVICE_TOKENS=TEST_ACTIVITY_SERVICE_TOKENS
)
class ActivityEndpointTests(SimpleTestCase):
    """Test activity event reception, persistence and error handling."""

    def setUp(self):
        self.client = APIClient()
        self.url = "/api/documents/activity-events/"
        self.user_id = str(uuid4())
        self.object_id = str(ObjectId())

        self.document = {
            "event_id": str(uuid4()),
            "event": "user_registered",
            "category": "user_activity",
            "service": "svc-identity",
            "timestamp": "2026-12-03T12:00:00.000Z",
            "actor_id": None,
            "data": {
                "user_id": self.user_id,
            },
            "metadata": {},
        }

        # Authenticate the default producing service.
        self.authenticate_service("svc-identity")

        # Mock persistence to prevent real MongoDB operations.
        self.repository_patcher = patch(
            "documents.activity_views.store_activity_event"
        )

        self.repository = self.repository_patcher.start()

        self.addCleanup(
            self.repository_patcher.stop
        )

        self.repository.side_effect = (
            self.build_created_result
        )

    def authenticate_service(self, service_name):
        token = TEST_ACTIVITY_SERVICE_TOKENS[service_name]

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {token}"
        )

    def build_created_result(self, document):
        """Build a simulated successful persistence result."""

        return {
            "created": True,
            "document": {
                **deepcopy(document),
                "_id": self.object_id,
            },
        }

    def assert_error_response(
        self,
        response,
        expected_status,
        expected_code,
    ):
        self.assertEqual(
            response.status_code,
            expected_status,
        )

        self.assertFalse(response.data["success"])

        self.assertEqual(
            response.data["code"],
            expected_code,
        )

        self.assertIn("message", response.data)

        self.assertEqual(
            set(response.data.keys()),
            {"success", "code", "message"},
        )

    def assert_success_response(
        self,
        response,
        expected_status,
        expected_code,
        event_id,
    ):
        self.assertEqual(
            response.status_code,
            expected_status,
        )

        self.assertTrue(response.data["success"])

        self.assertEqual(
            response.data["code"],
            expected_code,
        )

        self.assertIn("message", response.data)

        self.assertEqual(
            response.data["data"],
            {
                "id": self.object_id,
                "event_id": event_id,
            },
        )

        self.assertEqual(
            set(response.data.keys()),
            {"success", "code", "message", "data"},
        )

    def test_valid_identity_event(self):
        response = self.client.post(
            self.url,
            self.document,
            format="json",
        )

        self.assert_success_response(
            response,
            status.HTTP_201_CREATED,
            "activity_event_created",
            self.document["event_id"],
        )

        self.repository.assert_called_once_with(
            self.document
        )

    def test_valid_business_event(self):
        self.authenticate_service("svc-business")

        document = deepcopy(self.document)

        document.update({
            "event": "consumption_created",
            "category": "business_activity",
            "service": "svc-business",
            "actor_id": self.user_id,
            "data": {
                "user_id": self.user_id,
                "consumption_id": str(uuid4()),
            },
        })

        response = self.client.post(
            self.url,
            document,
            format="json",
        )

        self.assert_success_response(
            response,
            status.HTTP_201_CREATED,
            "activity_event_created",
            document["event_id"],
        )

        self.repository.assert_called_once_with(
            document
        )

    def test_valid_ai_event(self):
        self.authenticate_service("svc-ai")

        document = deepcopy(self.document)

        document.update({
            "event": "food_recognition_started",
            "category": "ai_processing",
            "service": "svc-ai",
            "actor_id": None,
            "data": {
                "user_id": self.user_id,
                "request_id": str(uuid4()),
                "processing_mode": "async",
            },
        })

        response = self.client.post(
            self.url,
            document,
            format="json",
        )

        self.assert_success_response(
            response,
            status.HTTP_201_CREATED,
            "activity_event_created",
            document["event_id"],
        )

        self.repository.assert_called_once_with(
            document
        )

    def test_valid_worker_event(self):
        self.authenticate_service("svc-ai")

        document = deepcopy(self.document)

        document.update({
            "event": "ai_processing_retried",
            "category": "worker_operations",
            "service": "svc-ai",
            "actor_id": None,
            "data": {
                "request_id": str(uuid4()),
                "message_id": "1796106240000-0",
                "attempt_number": 2,
            },
        })

        response = self.client.post(
            self.url,
            document,
            format="json",
        )

        self.assert_success_response(
            response,
            status.HTTP_201_CREATED,
            "activity_event_created",
            document["event_id"],
        )

        self.repository.assert_called_once_with(
            document
        )

    def test_identical_event_returns_idempotent_success(self):
        self.repository.side_effect = None

        self.repository.return_value = {
            "created": False,
            "document": {
                **deepcopy(self.document),
                "_id": self.object_id,
            },
        }

        response = self.client.post(
            self.url,
            self.document,
            format="json",
        )

        self.assert_success_response(
            response,
            status.HTTP_200_OK,
            "activity_event_already_exists",
            self.document["event_id"],
        )

        self.repository.assert_called_once_with(
            self.document
        )

    def test_conflicting_event_identifier(self):
        self.repository.side_effect = (
            ActivityEventConflictError(
                "Synthetic event conflict."
            )
        )

        response = self.client.post(
            self.url,
            self.document,
            format="json",
        )

        self.assert_error_response(
            response,
            status.HTTP_409_CONFLICT,
            "activity_event_conflict",
        )

        self.assertNotIn(
            "Synthetic event conflict.",
            response.content.decode("utf-8"),
        )

    def test_activity_storage_unavailable(self):
        self.repository.side_effect = (
            ActivityStorageUnavailableError(
                "Synthetic storage failure."
            )
        )

        with self.assertLogs(
            "documents.activity_exceptions",
            level="ERROR",
        ) as captured_logs:
            response = self.client.post(
                self.url,
                self.document,
                format="json",
            )

        self.assert_error_response(
            response,
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "activity_storage_unavailable",
        )

        self.assertNotIn(
            "Synthetic storage failure.",
            response.content.decode("utf-8"),
        )

        self.assertNotIn(
            "Synthetic storage failure.",
            "\n".join(captured_logs.output),
        )

    def test_mongodb_connection_failure(self):
        self.repository.side_effect = (
            ServerSelectionTimeoutError(
                "Synthetic MongoDB connection failure."
            )
        )

        with self.assertLogs(
            "documents.activity_exceptions",
            level="ERROR",
        ) as captured_logs:
            response = self.client.post(
                self.url,
                self.document,
                format="json",
            )

        self.assert_error_response(
            response,
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "activity_storage_unavailable",
        )

        self.assertNotIn(
            "Synthetic MongoDB connection failure.",
            response.content.decode("utf-8"),
        )

        self.assertNotIn(
            "Synthetic MongoDB connection failure.",
            "\n".join(captured_logs.output),
        )

    def test_mongodb_operation_failure(self):
        self.repository.side_effect = (
            OperationFailure(
                "Synthetic MongoDB operation failure."
            )
        )

        with self.assertLogs(
            "documents.activity_exceptions",
            level="ERROR",
        ):
            response = self.client.post(
                self.url,
                self.document,
                format="json",
            )

        self.assert_error_response(
            response,
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "activity_storage_unavailable",
        )

        self.assertNotIn(
            "Synthetic MongoDB operation failure.",
            response.content.decode("utf-8"),
        )

    def test_invalid_json(self):
        response = self.client.post(
            self.url,
            data='{"event":',
            content_type="application/json",
        )

        self.assert_error_response(
            response,
            status.HTTP_400_BAD_REQUEST,
            "invalid_activity_event",
        )

        self.repository.assert_not_called()

    def test_invalid_document_structure(self):
        document = deepcopy(self.document)
        del document["event_id"]

        response = self.client.post(
            self.url,
            document,
            format="json",
        )

        self.assert_error_response(
            response,
            status.HTTP_400_BAD_REQUEST,
            "invalid_activity_event",
        )

        self.repository.assert_not_called()

    def test_empty_document(self):
        response = self.client.post(
            self.url,
            {},
            format="json",
        )

        self.assert_error_response(
            response,
            status.HTTP_400_BAD_REQUEST,
            "invalid_activity_event",
        )

        self.repository.assert_not_called()

    def test_unsupported_media_type(self):
        response = self.client.post(
            self.url,
            data="invalid-content",
            content_type="text/plain",
        )

        self.assert_error_response(
            response,
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            "unsupported_media_type",
        )

        self.repository.assert_not_called()

    def test_producer_cannot_query_activity_history(self):
        response = self.client.get(self.url)

        self.assert_error_response(
            response,
            status.HTTP_403_FORBIDDEN,
            "unauthorized_event_source",
        )

        self.repository.assert_not_called()

    def test_put_method_not_allowed(self):
        response = self.client.put(
            self.url,
            self.document,
            format="json",
        )

        self.assert_error_response(
            response,
            status.HTTP_405_METHOD_NOT_ALLOWED,
            "method_not_allowed",
        )

        self.repository.assert_not_called()

    def test_delete_method_not_allowed(self):
        response = self.client.delete(self.url)

        self.assert_error_response(
            response,
            status.HTTP_405_METHOD_NOT_ALLOWED,
            "method_not_allowed",
        )

        self.repository.assert_not_called()

    def test_oversized_http_request(self):
        body = '{"content":"' + ("a" * 16384) + '"}'

        response = self.client.post(
            self.url,
            data=body,
            content_type="application/json",
        )

        self.assert_error_response(
            response,
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            "activity_event_too_large",
        )

        self.repository.assert_not_called()

    def test_oversized_activity_document(self):
        document = deepcopy(self.document)
        document["unexpected_field"] = "a" * 8192

        response = self.client.post(
            self.url,
            document,
            format="json",
        )

        self.assert_error_response(
            response,
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            "activity_event_too_large",
        )

        self.repository.assert_not_called()

    def test_sensitive_information_is_not_exposed(self):
        document = deepcopy(self.document)

        document["data"]["password"] = (
            "synthetic-sensitive-value"
        )

        response = self.client.post(
            self.url,
            document,
            format="json",
        )

        self.assert_error_response(
            response,
            status.HTTP_400_BAD_REQUEST,
            "invalid_activity_event",
        )

        self.assertNotIn(
            "synthetic-sensitive-value",
            response.content.decode("utf-8"),
        )

        self.repository.assert_not_called()

    def test_sensitive_value_in_allowed_field(self):
        self.authenticate_service("svc-ai")

        document = deepcopy(self.document)
        sensitive_value = "sk-12345678901234567890"

        document.update({
            "event": "conversation_memory_cleared",
            "category": "conversation_management",
            "service": "svc-ai",
            "actor_id": self.user_id,
            "data": {
                "user_id": self.user_id,
                "conversation_id": sensitive_value,
            },
        })

        response = self.client.post(
            self.url,
            document,
            format="json",
        )

        self.assert_error_response(
            response,
            status.HTTP_400_BAD_REQUEST,
            "invalid_activity_event",
        )

        self.assertNotIn(
            sensitive_value,
            response.content.decode("utf-8"),
        )

        self.repository.assert_not_called()

    @patch(
        "documents.activity_serializers.validate_activity_event"
    )
    def test_unexpected_internal_error(self, mock_validator):
        mock_validator.side_effect = RuntimeError(
            "synthetic-internal-error"
        )

        with self.assertLogs(
            "documents.activity_exceptions",
            level="ERROR",
        ) as captured_logs:
            response = self.client.post(
                self.url,
                self.document,
                format="json",
            )

        self.assert_error_response(
            response,
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "internal_error",
        )

        self.assertNotIn(
            "synthetic-internal-error",
            response.content.decode("utf-8"),
        )

        self.assertNotIn(
            "synthetic-internal-error",
            "\n".join(captured_logs.output),
        )

        self.repository.assert_not_called()

    def test_unexpected_repository_error(self):
        self.repository.side_effect = RuntimeError(
            "synthetic-repository-error"
        )

        with self.assertLogs(
            "documents.activity_exceptions",
            level="ERROR",
        ) as captured_logs:
            response = self.client.post(
                self.url,
                self.document,
                format="json",
            )

        self.assert_error_response(
            response,
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "internal_error",
        )

        self.assertNotIn(
            "synthetic-repository-error",
            response.content.decode("utf-8"),
        )

        self.assertNotIn(
            "synthetic-repository-error",
            "\n".join(captured_logs.output),
        )