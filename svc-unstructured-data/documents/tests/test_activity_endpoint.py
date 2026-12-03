from copy import deepcopy
from unittest.mock import patch
from uuid import uuid4

from django.test import SimpleTestCase, override_settings

from rest_framework import status
from rest_framework.test import APIClient


TEST_ACTIVITY_SERVICE_TOKENS = {
    "svc-identity": "a" * 64,
    "svc-business": "b" * 64,
    "svc-ai": "c" * 64,
}


@override_settings(
    ACTIVITY_SERVICE_TOKENS=TEST_ACTIVITY_SERVICE_TOKENS
)
class ActivityEndpointTests(SimpleTestCase):
    """Test HTTP activity event reception and error handling."""

    def setUp(self):
        self.client = APIClient()
        self.url = "/api/documents/activity-events/"
        self.user_id = str(uuid4())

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

        self.authenticate_service("svc-identity")

    def authenticate_service(self, service_name):
        token = TEST_ACTIVITY_SERVICE_TOKENS[service_name]

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {token}"
        )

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

    def test_valid_identity_event(self):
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

        self.assert_error_response(
            response,
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "activity_storage_unavailable",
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

        self.assert_error_response(
            response,
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "activity_storage_unavailable",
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

    def test_get_method_not_allowed(self):
        response = self.client.get(self.url)

        self.assert_error_response(
            response,
            status.HTTP_405_METHOD_NOT_ALLOWED,
            "method_not_allowed",
        )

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

    def test_delete_method_not_allowed(self):
        response = self.client.delete(self.url)

        self.assert_error_response(
            response,
            status.HTTP_405_METHOD_NOT_ALLOWED,
            "method_not_allowed",
        )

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