"""Unit tests for the AI activity event HTTP client."""

import os

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

import httpx

from app.clients.activity_event_client import (
    _get_activity_token,
    send_activity_event,
)


CLIENT_MODULE = "app.clients.activity_event_client"


class ActivityEventClientTests(TestCase):

    def setUp(self):
        self.event_id = str(uuid4())

        self.base_url = "http://svc-unstructured-data:8000"

        self.token = "synthetic-activity-token"

        self.document = {
            "event_id": self.event_id,
            "event": "food_recognition_started",
            "category": "ai_processing",
            "service": "svc-ai",
            "timestamp": "2026-12-05T20:30:00.000Z",
            "actor_id": None,
            "data": {
                "request_id": str(uuid4()),
                "processing_mode": "async",
            },
            "metadata": {},
        }

        self.environment = {
            "UNSTRUCTURED_DATA_SERVICE_URL": self.base_url,
            "ACTIVITY_AI_TOKEN": self.token,
        }

        environment_patcher = patch.dict(
            os.environ,
            self.environment,
            clear=True,
        )

        environment_patcher.start()
        self.addCleanup(environment_patcher.stop)

        self.temporary_directory = TemporaryDirectory()

        self.addCleanup(
            self.temporary_directory.cleanup
        )

        self.token_file = (
            Path(self.temporary_directory.name)
            / "activity_ai_token"
        )

        file_patcher = patch(
            f"{CLIENT_MODULE}.DEFAULT_ACTIVITY_TOKEN_FILE",
            str(self.token_file),
        )

        file_patcher.start()
        self.addCleanup(file_patcher.stop)

        http_patcher = patch(
            f"{CLIENT_MODULE}.httpx.post"
        )

        self.mock_post = http_patcher.start()
        self.addCleanup(http_patcher.stop)

        self.mock_post.return_value = (
            self.success_response()
        )

    def success_response(
        self,
        status_code=201,
        code="activity_event_created",
        **overrides,
    ):
        """Build a synthetic successful HTTP response."""

        payload = {
            "success": True,
            "code": code,
            "data": {
                "id": "674c4a9e1a2b3c4d5e6f7890",
                "event_id": self.event_id,
            },
        }

        payload.update(overrides)

        return httpx.Response(
            status_code=status_code,
            json=payload,
        )

    # Authentication configuration

    def test_loads_token_from_environment(self):
        self.assertEqual(
            _get_activity_token(),
            self.token,
        )

    def test_loads_token_from_default_secret_file(self):
        self.token_file.write_text(
            "file-activity-token\n",
            encoding="utf-8",
        )

        self.assertEqual(
            _get_activity_token(),
            "file-activity-token",
        )

    def test_loads_token_from_explicit_secret_file(self):
        explicit_file = (
            Path(self.temporary_directory.name)
            / "custom_token"
        )

        explicit_file.write_text(
            "custom-activity-token",
            encoding="utf-8",
        )

        os.environ["ACTIVITY_AI_TOKEN_FILE"] = (
            str(explicit_file)
        )

        self.assertEqual(
            _get_activity_token(),
            "custom-activity-token",
        )

    def test_secret_file_takes_priority_over_environment(self):
        self.token_file.write_text(
            "preferred-token",
            encoding="utf-8",
        )

        self.assertEqual(
            _get_activity_token(),
            "preferred-token",
        )

    def test_missing_explicit_file_does_not_fallback(self):
        os.environ["ACTIVITY_AI_TOKEN_FILE"] = (
            str(self.token_file)
        )

        self.assertEqual(
            _get_activity_token(),
            "",
        )

    def test_unreadable_secret_file_does_not_fallback(self):
        self.token_file.write_text(
            "synthetic-token",
            encoding="utf-8",
        )

        with patch(
            "pathlib.Path.read_text",
            side_effect=OSError("Synthetic file error"),
        ):
            self.assertEqual(
                _get_activity_token(),
                "",
            )

    def test_empty_secret_file_does_not_fallback(self):
        self.token_file.write_text(
            "   \n",
            encoding="utf-8",
        )

        self.assertEqual(
            _get_activity_token(),
            "",
        )

    def test_token_is_trimmed(self):
        os.environ["ACTIVITY_AI_TOKEN"] = (
            "  synthetic-token  "
        )

        self.assertEqual(
            _get_activity_token(),
            "synthetic-token",
        )

    def test_legacy_token_is_not_used(self):
        os.environ.pop("ACTIVITY_AI_TOKEN")

        os.environ["UNSTRUCTURED_DATA_SERVICE_TOKEN"] = (
            "synthetic-legacy-token"
        )

        self.assertEqual(
            _get_activity_token(),
            "",
        )

    # Request configuration

    def test_sends_expected_http_request(self):
        result = send_activity_event(self.document)

        self.assertTrue(result["success"])

        self.mock_post.assert_called_once_with(
            f"{self.base_url}/api/documents/activity-events/",
            json=self.document,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
            },
            timeout=2.0,
            follow_redirects=False,
        )

    def test_normalizes_base_url(self):
        os.environ["UNSTRUCTURED_DATA_SERVICE_URL"] = (
            f"  {self.base_url}/  "
        )

        result = send_activity_event(self.document)

        self.assertTrue(result["success"])

        self.assertEqual(
            self.mock_post.call_args.args[0],
            f"{self.base_url}/api/documents/activity-events/",
        )

    def test_missing_service_url_prevents_delivery(self):
        os.environ.pop("UNSTRUCTURED_DATA_SERVICE_URL")

        result = send_activity_event(self.document)

        self.assertFalse(result["success"])

        self.assertEqual(
            result["error"],
            "service_not_configured",
        )

        self.mock_post.assert_not_called()

    def test_missing_token_prevents_delivery(self):
        os.environ.pop("ACTIVITY_AI_TOKEN")

        result = send_activity_event(self.document)

        self.assertFalse(result["success"])

        self.assertEqual(
            result["error"],
            "authentication_not_configured",
        )

        self.mock_post.assert_not_called()

    def test_invalid_document_prevents_delivery(self):
        for document in (
            None,
            [],
            "invalid-document",
            {},
            {"event_id": ""},
            {"event_id": None},
        ):
            with self.subTest(document=document):
                result = send_activity_event(document)

                self.assertFalse(result["success"])

                self.assertEqual(
                    result["error"],
                    "invalid_document",
                )

        self.mock_post.assert_not_called()

    # Successful HTTP responses

    def test_accepts_created_activity_event(self):
        result = send_activity_event(self.document)

        self.assertEqual(
            result,
            {
                "success": True,
                "code": "activity_event_created",
                "status_code": 201,
                "event_id": self.event_id,
            },
        )

    def test_accepts_idempotent_activity_event(self):
        self.mock_post.return_value = (
            self.success_response(
                status_code=200,
                code="activity_event_already_exists",
            )
        )

        result = send_activity_event(self.document)

        self.assertEqual(
            result,
            {
                "success": True,
                "code": "activity_event_already_exists",
                "status_code": 200,
                "event_id": self.event_id,
            },
        )

    def test_rejects_invalid_success_responses(self):
        invalid_payloads = (
            {"success": False},
            {"success": 1},
            {"code": "unexpected_code"},
            {"data": None},
            {"data": []},
            {
                "data": {
                    "id": "674c4a9e1a2b3c4d5e6f7890",
                    "event_id": str(uuid4()),
                },
            },
            {
                "data": {
                    "id": "invalid-object-id",
                    "event_id": self.event_id,
                },
            },
            {
                "data": {
                    "id": "z" * 24,
                    "event_id": self.event_id,
                },
            },
            {
                "data": {
                    "id": None,
                    "event_id": self.event_id,
                },
            },
        )

        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                self.mock_post.return_value = (
                    self.success_response(**payload)
                )

                result = send_activity_event(
                    self.document
                )

                self.assertFalse(result["success"])

                self.assertEqual(
                    result["error"],
                    "invalid_service_response",
                )

                self.assertEqual(
                    result["status_code"],
                    201,
                )

    def test_rejects_non_object_success_response(self):
        self.mock_post.return_value = httpx.Response(
            201,
            json=[],
        )

        result = send_activity_event(self.document)

        self.assertEqual(
            result["error"],
            "invalid_service_response",
        )

    def test_rejects_invalid_json_response(self):
        self.mock_post.return_value = httpx.Response(
            201,
            text="not-json",
        )

        result = send_activity_event(self.document)

        self.assertFalse(result["success"])

        self.assertEqual(
            result["error"],
            "invalid_service_response",
        )

    # HTTP errors

    def test_normalizes_authorized_http_errors(self):
        expected_errors = {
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

        for status_code, expected_error in (
            expected_errors.items()
        ):
            with self.subTest(status_code=status_code):
                self.mock_post.return_value = (
                    httpx.Response(status_code)
                )

                result = send_activity_event(
                    self.document
                )

                self.assertEqual(
                    result,
                    {
                        "success": False,
                        "error": expected_error,
                        "status_code": status_code,
                    },
                )

    def test_rejects_unexpected_http_responses(self):
        for status_code in (202, 204, 302, 404, 429, 502):
            with self.subTest(status_code=status_code):
                self.mock_post.return_value = (
                    httpx.Response(status_code)
                )

                result = send_activity_event(
                    self.document
                )

                self.assertFalse(result["success"])

                self.assertEqual(
                    result["error"],
                    "unexpected_response",
                )

    # Communication errors

    def test_handles_network_timeout(self):
        self.mock_post.side_effect = (
            httpx.ReadTimeout("Synthetic timeout")
        )

        result = send_activity_event(self.document)

        self.assertEqual(
            result["error"],
            "timeout",
        )

        self.mock_post.assert_called_once()

    def test_handles_connection_error(self):
        self.mock_post.side_effect = (
            httpx.ConnectError("Synthetic connection error")
        )

        result = send_activity_event(self.document)

        self.assertEqual(
            result["error"],
            "service_unavailable",
        )

        self.mock_post.assert_called_once()

    def test_handles_generic_request_error(self):
        self.mock_post.side_effect = (
            httpx.RequestError("Synthetic request error")
        )

        result = send_activity_event(self.document)

        self.assertEqual(
            result["error"],
            "communication_error",
        )

    def test_handles_invalid_service_url(self):
        self.mock_post.side_effect = (
            httpx.InvalidURL("Synthetic invalid URL")
        )

        result = send_activity_event(self.document)

        self.assertEqual(
            result["error"],
            "service_not_configured",
        )

    def test_handles_document_serialization_errors(self):
        for exception in (
            ValueError("Synthetic serialization error"),
            TypeError("Synthetic serialization error"),
        ):
            with self.subTest(exception=exception):
                self.mock_post.side_effect = exception

                result = send_activity_event(
                    self.document
                )

                self.assertEqual(
                    result["error"],
                    "invalid_document",
                )