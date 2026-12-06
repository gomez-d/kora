"""Unit tests for the Business activity event HTTP client."""

from unittest.mock import Mock, patch
from uuid import uuid4

from django.test import SimpleTestCase, override_settings
from requests.exceptions import (
    ConnectionError,
    RequestException,
    Timeout,
)

from activity.event_builder import build_activity_event
from clients.activity_event_client import (
    send_activity_event,
    ACTIVITY_EVENT_ENDPOINT,
    REQUEST_TIMEOUT,
)


@override_settings(
    UNSTRUCTURED_DATA_SERVICE_URL="http://unstructured-data.test",
    ACTIVITY_BUSINESS_TOKEN="synthetic-activity-token",
)
class ActivityEventClientTests(SimpleTestCase):

    def setUp(self):
        self.user_id = uuid4()

        self.document = build_activity_event(
            event="nutritional_profile_created",
            actor_id=self.user_id,
            data={
                "user_id": self.user_id, "profile_id": uuid4(),
            },
        )

        self.document_id = "507f1f77bcf86cd799439011"

        self.expected_url = (
            "http://unstructured-data.test"
            f"{ACTIVITY_EVENT_ENDPOINT}"
        )

        patcher = patch(
            "clients.activity_event_client.requests.post"
        )

        self.mock_post = patcher.start()
        self.addCleanup(patcher.stop)

    def mock_response(self, status_code, payload):
        """Configure a simulated HTTP response."""

        response = Mock()
        response.status_code = status_code
        response.json.return_value = payload

        self.mock_post.return_value = response

        return response

    def success_payload(self, code):
        """Build a valid storage confirmation."""

        return {
            "success": True,
            "code": code,
            "data": {
                "id": self.document_id,
                "event_id": self.document["event_id"],
            },
        }

    def test_created_event_is_confirmed(self):
        self.mock_response(
            201,
            self.success_payload("activity_event_created"),
        )

        result = send_activity_event(self.document)

        self.assertTrue(result["success"])
        self.assertEqual(result["status_code"], 201)
        self.assertEqual(
            result["code"],
            "activity_event_created",
        )
        self.assertEqual(
            result["event_id"],
            self.document["event_id"],
        )

    def test_existing_event_is_confirmed(self):
        self.mock_response(
            200,
            self.success_payload(
                "activity_event_already_exists"
            ),
        )

        result = send_activity_event(self.document)

        self.assertTrue(result["success"])
        self.assertEqual(result["status_code"], 200)
        self.assertEqual(
            result["code"],
            "activity_event_already_exists",
        )

    def test_request_uses_expected_configuration(self):
        self.mock_response(
            201,
            self.success_payload("activity_event_created"),
        )

        send_activity_event(self.document)

        self.mock_post.assert_called_once_with(
            self.expected_url,
            json=self.document,
            headers={
                "Authorization": (
                    "Bearer synthetic-activity-token"
                ),
                "Content-Type": "application/json",
            },
            timeout=REQUEST_TIMEOUT,
            allow_redirects=False,
        )

    @override_settings(
        UNSTRUCTURED_DATA_SERVICE_URL=(
            "http://unstructured-data.test/"
        )
    )
    def test_base_url_trailing_slash_is_normalized(self):
        self.mock_response(
            201,
            self.success_payload("activity_event_created"),
        )

        send_activity_event(self.document)

        self.assertEqual(
            self.mock_post.call_args.args[0],
            self.expected_url,
        )

    @override_settings(
        UNSTRUCTURED_DATA_SERVICE_TOKEN="legacy-audit-token"
    )
    def test_activity_token_is_independent_from_audit_token(self):
        self.mock_response(
            201,
            self.success_payload("activity_event_created"),
        )

        send_activity_event(self.document)

        headers = self.mock_post.call_args.kwargs["headers"]

        self.assertEqual(
            headers["Authorization"],
            "Bearer synthetic-activity-token",
        )
        self.assertNotIn(
            "legacy-audit-token",
            headers["Authorization"],
        )

    @override_settings(UNSTRUCTURED_DATA_SERVICE_URL="")
    def test_missing_service_url_prevents_delivery(self):
        result = send_activity_event(self.document)

        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "service_not_configured",
        )

        self.mock_post.assert_not_called()

    @override_settings(ACTIVITY_BUSINESS_TOKEN="")
    def test_missing_activity_token_prevents_delivery(self):
        result = send_activity_event(self.document)

        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "authentication_not_configured",
        )

        self.mock_post.assert_not_called()

    def test_invalid_document_is_rejected(self):
        for document in (None, [], "invalid", 123):
            with self.subTest(document=document):
                result = send_activity_event(document)

                self.assertFalse(result["success"])
                self.assertEqual(
                    result["error"],
                    "invalid_document",
                )

        self.mock_post.assert_not_called()

    def test_missing_event_id_is_rejected(self):
        document = self.document.copy()
        document.pop("event_id")

        result = send_activity_event(document)

        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "invalid_document",
        )

        self.mock_post.assert_not_called()

    def test_known_http_errors_are_handled(self):
        cases = {
            400: "invalid_activity_event",
            401: "invalid_service_credentials",
            403: "unauthorized_event_source",
            405: "method_not_allowed",
            409: "activity_event_conflict",
            413: "activity_event_too_large",
            415: "unsupported_media_type",
            500: "internal_error",
            503: "activity_storage_unavailable",
        }

        for status_code, expected_error in cases.items():
            with self.subTest(status_code=status_code):
                self.mock_response(status_code, {})

                result = send_activity_event(
                    self.document
                )

                self.assertFalse(result["success"])
                self.assertEqual(
                    result["error"],
                    expected_error,
                )
                self.assertEqual(
                    result["status_code"],
                    status_code,
                )

    def test_unexpected_http_status_is_handled(self):
        for status_code in (202, 204, 301, 302, 404, 429):
            with self.subTest(status_code=status_code):
                self.mock_response(status_code, {})

                result = send_activity_event(
                    self.document
                )

                self.assertFalse(result["success"])
                self.assertEqual(
                    result["error"],
                    "unexpected_response",
                )

    def test_invalid_json_response_is_rejected(self):
        response = self.mock_response(201, {})
        response.json.side_effect = ValueError(
            "Invalid JSON"
        )

        result = send_activity_event(self.document)

        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "invalid_success_response",
        )

    def test_non_object_success_response_is_rejected(self):
        for payload in (None, [], "invalid"):
            with self.subTest(payload=payload):
                self.mock_response(201, payload)

                result = send_activity_event(
                    self.document
                )

                self.assertFalse(result["success"])
                self.assertEqual(
                    result["error"],
                    "invalid_success_response",
                )

    def test_unsuccessful_storage_confirmation_is_rejected(self):
        payload = self.success_payload(
            "activity_event_created"
        )
        payload["success"] = False

        self.mock_response(201, payload)

        result = send_activity_event(self.document)

        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "invalid_success_response",
        )

    def test_mismatched_response_code_is_rejected(self):
        cases = [
            (201, "activity_event_already_exists"),
            (200, "activity_event_created"),
            (201, "unexpected_code"),
        ]

        for status_code, code in cases:
            with self.subTest(
                status_code=status_code,
                code=code,
            ):
                self.mock_response(
                    status_code,
                    self.success_payload(code),
                )

                result = send_activity_event(
                    self.document
                )

                self.assertFalse(result["success"])
                self.assertEqual(
                    result["error"],
                    "invalid_success_response",
                )

    def test_missing_storage_data_is_rejected(self):
        payload = self.success_payload(
            "activity_event_created"
        )
        payload.pop("data")

        self.mock_response(201, payload)

        result = send_activity_event(self.document)

        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "invalid_success_response",
        )

    def test_mismatched_event_id_is_rejected(self):
        payload = self.success_payload(
            "activity_event_created"
        )
        payload["data"]["event_id"] = str(uuid4())

        self.mock_response(201, payload)

        result = send_activity_event(self.document)

        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "invalid_success_response",
        )

    def test_invalid_document_id_is_rejected(self):
        invalid_ids = [
            None,
            "",
            "invalid-id",
            "z" * 24,
            "a" * 23,
            "a" * 25,
            123,
        ]

        for document_id in invalid_ids:
            with self.subTest(document_id=document_id):
                payload = self.success_payload(
                    "activity_event_created"
                )

                payload["data"]["id"] = document_id

                self.mock_response(201, payload)

                result = send_activity_event(
                    self.document
                )

                self.assertFalse(result["success"])
                self.assertEqual(
                    result["error"],
                    "invalid_success_response",
                )

    def test_timeout_is_handled(self):
        self.mock_post.side_effect = Timeout()

        result = send_activity_event(self.document)

        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "timeout")

    def test_connection_error_is_handled(self):
        self.mock_post.side_effect = ConnectionError()

        result = send_activity_event(self.document)

        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "service_unavailable",
        )

    def test_request_exception_is_handled(self):
        self.mock_post.side_effect = RequestException()

        result = send_activity_event(self.document)

        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "communication_error",
        )

    def test_serialization_error_is_handled(self):
        self.mock_post.side_effect = TypeError(
            "Invalid JSON value"
        )

        result = send_activity_event(self.document)

        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "invalid_document",
        )

    def test_delivery_failure_does_not_trigger_automatic_retry(self):
        self.mock_response(503, {})

        result = send_activity_event(self.document)

        self.assertFalse(result["success"])

        self.mock_post.assert_called_once()

    def test_repeated_delivery_preserves_event_identifier(self):
        self.mock_response(
            201,
            self.success_payload("activity_event_created"),
        )

        first_result = send_activity_event(self.document)

        self.mock_response(
            200,
            self.success_payload(
                "activity_event_already_exists"
            ),
        )

        second_result = send_activity_event(self.document)

        self.assertTrue(first_result["success"])
        self.assertTrue(second_result["success"])

        self.assertEqual(
            first_result["event_id"],
            second_result["event_id"],
        )

        self.assertEqual(self.mock_post.call_count, 2)

        for call in self.mock_post.call_args_list:
            self.assertEqual(
                call.kwargs["json"]["event_id"],
                self.document["event_id"],
            )

    def test_failure_logs_do_not_expose_sensitive_values(self):
        self.mock_post.side_effect = RequestException(
            "synthetic-activity-token"
        )

        with self.assertLogs(
            "clients.activity_event_client",
            level="WARNING",
        ) as captured:
            result = send_activity_event(self.document)

        self.assertFalse(result["success"])

        logs = "\n".join(captured.output)

        self.assertNotIn(
            "synthetic-activity-token",
            logs,
        )
        self.assertNotIn(
            str(self.user_id),
            logs,
        )
        self.assertIn(
            "communication_error",
            logs,
        )
