"""Unit tests for the AI activity event service."""

from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from app.activity.event_service import record_activity_event


SERVICE_MODULE = "app.activity.event_service"


class ActivityEventServiceTests(TestCase):

    def setUp(self):
        self.user_id = uuid4()
        self.request_id = uuid4()

        self.arguments = {
            "event": "food_recognition_started",
            "actor_id": None,
            "data": {
                "request_id": self.request_id,
                "processing_mode": "async",
                "user_id": self.user_id,
            },
        }

        delivery_patcher = patch(
            f"{SERVICE_MODULE}.send_activity_event"
        )

        self.mock_delivery = delivery_patcher.start()
        self.addCleanup(delivery_patcher.stop)

        self.mock_delivery.side_effect = (
            self.successful_delivery
        )

    def successful_delivery(self, document):
        """Build a synthetic successful delivery response."""

        return {
            "success": True,
            "code": "activity_event_created",
            "status_code": 201,
            "event_id": document["event_id"],
        }

    def record_event(self, **overrides):
        """Record an activity event with optional overrides."""

        arguments = deepcopy(self.arguments)
        arguments.update(overrides)

        return record_activity_event(**arguments)

    # Successful activity recording

    def test_records_valid_activity_event(self):
        result = self.record_event()

        self.assertTrue(result["success"])

        self.assertEqual(
            result["code"],
            "activity_event_created",
        )

        self.assertEqual(
            result["status_code"],
            201,
        )

        self.mock_delivery.assert_called_once()

    def test_delivers_normalized_document(self):
        self.record_event()

        document = self.mock_delivery.call_args.args[0]

        self.assertEqual(
            document["event"],
            "food_recognition_started",
        )

        self.assertEqual(
            document["category"],
            "ai_processing",
        )

        self.assertEqual(
            document["service"],
            "svc-ai",
        )

        self.assertIsNone(document["actor_id"])

        self.assertEqual(
            document["data"],
            {
                "request_id": str(self.request_id),
                "processing_mode": "async",
                "user_id": str(self.user_id),
            },
        )

        self.assertEqual(
            document["metadata"],
            {},
        )

    def test_preserves_generated_event_identifier(self):
        result = self.record_event()

        document = self.mock_delivery.call_args.args[0]

        self.assertEqual(
            result["event_id"],
            document["event_id"],
        )

    def test_records_synchronous_activity(self):
        result = self.record_event(
            actor_id=self.user_id,
            data={
                "request_id": self.request_id,
                "processing_mode": "sync",
                "user_id": self.user_id,
            },
        )

        self.assertTrue(result["success"])

        document = self.mock_delivery.call_args.args[0]

        self.assertEqual(
            document["actor_id"],
            str(self.user_id),
        )

        self.assertEqual(
            document["data"]["processing_mode"],
            "sync",
        )

    def test_records_conversation_activity(self):
        conversation_id = str(uuid4())

        result = self.record_event(
            event="conversation_memory_cleared",
            actor_id=self.user_id,
            data={
                "conversation_id": conversation_id,
                "user_id": self.user_id,
            },
        )

        self.assertTrue(result["success"])

        document = self.mock_delivery.call_args.args[0]

        self.assertEqual(
            document["category"],
            "conversation_management",
        )

        self.assertEqual(
            document["data"],
            {
                "conversation_id": conversation_id,
                "user_id": str(self.user_id),
            },
        )

    def test_records_worker_activity(self):
        result = self.record_event(
            event="ai_processing_retried",
            actor_id=None,
            data={
                "message_id": "1730000000000-0",
                "attempt_number": 2,
                "request_id": self.request_id,
            },
        )

        self.assertTrue(result["success"])

        document = self.mock_delivery.call_args.args[0]

        self.assertEqual(
            document["category"],
            "worker_operations",
        )

        self.assertIsNone(document["actor_id"])

        self.assertEqual(
            document["data"]["attempt_number"],
            2,
        )

    def test_records_authorized_metadata(self):
        correlation_id = uuid4()
        source_event_id = uuid4()

        self.record_event(
            metadata={
                "correlation_id": correlation_id,
                "source_event_id": source_event_id,
                "duration_ms": 250,
            }
        )

        document = self.mock_delivery.call_args.args[0]

        self.assertEqual(
            document["metadata"],
            {
                "correlation_id": str(correlation_id),
                "source_event_id": str(source_event_id),
                "duration_ms": 250,
            },
        )

    def test_accepts_idempotent_delivery_response(self):
        def idempotent_delivery(document):
            return {
                "success": True,
                "code": "activity_event_already_exists",
                "status_code": 200,
                "event_id": document["event_id"],
            }

        self.mock_delivery.side_effect = (
            idempotent_delivery
        )

        result = self.record_event()

        self.assertTrue(result["success"])

        self.assertEqual(
            result["code"],
            "activity_event_already_exists",
        )

        self.assertEqual(
            result["status_code"],
            200,
        )

    # Invalid activity events

    def test_rejects_unauthorized_event(self):
        result = self.record_event(
            event="user_registered"
        )

        self.assertFalse(result["success"])

        self.assertEqual(
            result["error"],
            "invalid_activity_event",
        )

        self.mock_delivery.assert_not_called()

    def test_rejects_invalid_actor(self):
        result = self.record_event(
            actor_id=self.user_id
        )

        self.assertFalse(result["success"])

        self.assertEqual(
            result["error"],
            "invalid_activity_event",
        )

        self.mock_delivery.assert_not_called()

    def test_rejects_missing_required_data(self):
        result = self.record_event(
            data={
                "processing_mode": "async",
            }
        )

        self.assertFalse(result["success"])

        self.assertEqual(
            result["error"],
            "invalid_activity_event",
        )

        self.mock_delivery.assert_not_called()

    def test_rejects_unauthorized_sensitive_data(self):
        data = {
            **self.arguments["data"],
            "prompt": "Synthetic private prompt",
        }

        result = self.record_event(data=data)

        self.assertFalse(result["success"])

        self.assertEqual(
            result["error"],
            "invalid_activity_event",
        )

        self.mock_delivery.assert_not_called()

    def test_rejects_invalid_metadata(self):
        result = self.record_event(
            metadata={
                "duration_ms": -1,
            }
        )

        self.assertFalse(result["success"])

        self.assertEqual(
            result["error"],
            "invalid_activity_event",
        )

        self.mock_delivery.assert_not_called()

    # Builder failures

    def test_handles_builder_validation_errors(self):
        for exception in (
            ValueError("Synthetic validation error"),
            TypeError("Synthetic type error"),
        ):
            with self.subTest(exception=exception):
                with patch(
                    f"{SERVICE_MODULE}.build_activity_event",
                    side_effect=exception,
                ):
                    result = self.record_event()

                self.assertEqual(
                    result,
                    {
                        "success": False,
                        "error": "invalid_activity_event",
                        "status_code": None,
                    },
                )

        self.mock_delivery.assert_not_called()

    def test_handles_unexpected_builder_error(self):
        with patch(
            f"{SERVICE_MODULE}.build_activity_event",
            side_effect=RuntimeError(
                "Synthetic builder failure"
            ),
        ):
            result = self.record_event()

        self.assertEqual(
            result,
            {
                "success": False,
                "error": "unexpected_builder_error",
                "status_code": None,
            },
        )

        self.mock_delivery.assert_not_called()

    # Delivery failures

    def test_preserves_standardized_delivery_errors(self):
        self.mock_delivery.side_effect = None

        for error, status_code in (
            ("timeout", None),
            ("service_unavailable", None),
            ("authentication_not_configured", None),
            ("invalid_service_credentials", 401),
            ("unauthorized_event_source", 403),
            ("activity_event_conflict", 409),
            ("activity_storage_unavailable", 503),
        ):
            with self.subTest(error=error):
                expected_result = {
                    "success": False,
                    "error": error,
                    "status_code": status_code,
                }

                self.mock_delivery.return_value = (
                    expected_result
                )

                result = self.record_event()

                self.assertEqual(
                    result,
                    expected_result,
                )

    def test_handles_unexpected_delivery_error(self):
        self.mock_delivery.side_effect = RuntimeError(
            "Synthetic delivery failure"
        )

        result = self.record_event()

        self.assertEqual(
            result,
            {
                "success": False,
                "error": "unexpected_delivery_error",
                "status_code": None,
            },
        )

        self.mock_delivery.assert_called_once()

    def test_does_not_retry_failed_delivery(self):
        self.mock_delivery.side_effect = None

        self.mock_delivery.return_value = {
            "success": False,
            "error": "timeout",
            "status_code": None,
        }

        result = self.record_event()

        self.assertFalse(result["success"])

        self.mock_delivery.assert_called_once()

    # Data integrity and logging

    def test_does_not_modify_original_input(self):
        data = deepcopy(self.arguments["data"])

        metadata = {
            "correlation_id": uuid4(),
            "duration_ms": 100,
        }

        original_data = deepcopy(data)
        original_metadata = deepcopy(metadata)

        record_activity_event(
            event="food_recognition_started",
            actor_id=None,
            data=data,
            metadata=metadata,
        )

        self.assertEqual(data, original_data)

        self.assertEqual(
            metadata,
            original_metadata,
        )

    def test_does_not_expose_raw_exception_in_logs(self):
        self.mock_delivery.side_effect = RuntimeError(
            "synthetic-sensitive-information"
        )

        with self.assertLogs(
            SERVICE_MODULE,
            level="WARNING",
        ) as captured:
            result = self.record_event()

        logs = "\n".join(captured.output)

        self.assertFalse(result["success"])

        self.assertIn(
            "unexpected_delivery_error",
            logs,
        )

        self.assertNotIn(
            "synthetic-sensitive-information",
            logs,
        )