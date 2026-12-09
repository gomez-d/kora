"""Unit tests for the Business activity event service."""

from copy import deepcopy
from unittest.mock import patch
from uuid import uuid4

from django.db import transaction
from django.test import SimpleTestCase, TransactionTestCase

from activity.event_service import record_activity_event


class ActivityEventServiceTests(SimpleTestCase):

    def setUp(self):
        self.user_id = uuid4()

        self.arguments = {
            "event": "nutritional_profile_updated",
            "actor_id": self.user_id,
            "data": {
                "user_id": self.user_id, "profile_id": uuid4(),
                "modified_fields": ["weight"],
            },
        }

        patcher = patch(
            "activity.event_service.send_activity_event"
        )

        self.mock_send = patcher.start()
        self.addCleanup(patcher.stop)

        self.mock_send.return_value = {
            "success": True,
            "code": "activity_event_created",
            "status_code": 201,
        }

    def test_immediate_delivery(self):
        result = record_activity_event(**self.arguments)

        self.assertTrue(result["success"])
        self.mock_send.assert_called_once()

        document = self.mock_send.call_args.args[0]

        self.assertEqual(
            document["event"],
            "nutritional_profile_updated",
        )
        self.assertEqual(
            document["service"],
            "svc-business",
        )
        self.assertEqual(
            document["actor_id"],
            str(self.user_id),
        )
        self.assertEqual(
            document["data"]["user_id"],
            str(self.user_id),
        )

    def test_delivery_preserves_metadata(self):
        correlation_id = uuid4()

        result = record_activity_event(
            **self.arguments,
            metadata={
                "correlation_id": correlation_id,
                "duration_ms": 150,
            },
        )

        self.assertTrue(result["success"])

        document = self.mock_send.call_args.args[0]

        self.assertEqual(
            document["metadata"],
            {
                "correlation_id": str(correlation_id),
                "duration_ms": 150,
            },
        )

    def test_invalid_event_prevents_delivery(self):
        arguments = {
            **self.arguments,
            "event": "unauthorized_event",
        }

        result = record_activity_event(**arguments)

        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "invalid_activity_event",
        )

        self.mock_send.assert_not_called()

    def test_invalid_data_prevents_delivery(self):
        arguments = {
            **self.arguments,
            "data": {
                "user_id": self.user_id, "profile_id": uuid4(),
                "modified_fields": ["password"],
            },
        }

        result = record_activity_event(**arguments)

        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "invalid_activity_event",
        )

        self.mock_send.assert_not_called()

    def test_delivery_failure_is_returned(self):
        self.mock_send.return_value = {
            "success": False,
            "error": "service_unavailable",
            "status_code": None,
        }

        result = record_activity_event(**self.arguments)

        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "service_unavailable",
        )

        self.mock_send.assert_called_once()

    def test_unexpected_delivery_error_is_handled(self):
        self.mock_send.side_effect = RuntimeError(
            "Unexpected delivery failure"
        )

        result = record_activity_event(**self.arguments)

        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "unexpected_delivery_error",
        )

    @patch("activity.event_service.build_activity_event")
    def test_unexpected_builder_error_is_handled(
        self,
        mock_builder,
    ):
        mock_builder.side_effect = RuntimeError(
            "Unexpected builder failure"
        )

        result = record_activity_event(**self.arguments)

        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "unexpected_builder_error",
        )

        self.mock_send.assert_not_called()

    @patch(
        "activity.event_service.transaction.get_connection"
    )
    def test_after_commit_without_active_transaction(
        self,
        mock_connection,
    ):
        mock_connection.return_value.in_atomic_block = False

        result = record_activity_event(
            **self.arguments,
            after_commit=True,
        )

        self.assertTrue(result["success"])
        self.mock_send.assert_called_once()

    @patch("activity.event_service.transaction.on_commit")
    @patch(
        "activity.event_service.transaction.get_connection"
    )
    def test_scheduling_failure_is_handled(
        self,
        mock_connection,
        mock_on_commit,
    ):
        mock_connection.return_value.in_atomic_block = True

        mock_on_commit.side_effect = RuntimeError(
            "Unable to schedule callback"
        )

        result = record_activity_event(
            **self.arguments,
            after_commit=True,
        )

        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "activity_scheduling_error",
        )

        self.mock_send.assert_not_called()

    def test_recording_does_not_modify_input(self):
        original_arguments = deepcopy(self.arguments)

        record_activity_event(**self.arguments)

        self.assertEqual(
            self.arguments,
            original_arguments,
        )

    def test_unexpected_error_logs_are_sanitized(self):
        sensitive_value = "synthetic-sensitive-value"

        self.mock_send.side_effect = RuntimeError(
            sensitive_value
        )

        with self.assertLogs(
            "activity.event_service",
            level="WARNING",
        ) as captured:
            result = record_activity_event(
                **self.arguments
            )

        self.assertFalse(result["success"])

        logs = "\n".join(captured.output)

        self.assertNotIn(sensitive_value, logs)
        self.assertNotIn(str(self.user_id), logs)
        self.assertIn(
            "unexpected_delivery_error",
            logs,
        )


class ActivityEventTransactionTests(TransactionTestCase):

    def setUp(self):
        self.user_id = uuid4()

        self.arguments = {
            "event": "nutritional_profile_updated",
            "actor_id": self.user_id,
            "data": {
                "user_id": self.user_id, "profile_id": uuid4(),
                "modified_fields": ["weight"],
            },
        }

        patcher = patch(
            "activity.event_service.send_activity_event"
        )

        self.mock_send = patcher.start()
        self.addCleanup(patcher.stop)

        self.mock_send.return_value = {
            "success": True,
            "code": "activity_event_created",
            "status_code": 201,
        }

    def test_event_is_delivered_after_commit(self):
        with transaction.atomic():
            result = record_activity_event(
                **self.arguments,
                after_commit=True,
            )

            self.assertTrue(result["success"])
            self.assertEqual(
                result["code"],
                "activity_event_scheduled",
            )

            self.mock_send.assert_not_called()

        self.mock_send.assert_called_once()

    def test_event_is_discarded_after_rollback(self):
        with self.assertRaises(RuntimeError):
            with transaction.atomic():
                record_activity_event(
                    **self.arguments,
                    after_commit=True,
                )

                self.mock_send.assert_not_called()

                raise RuntimeError("Rollback test")

        self.mock_send.assert_not_called()

    def test_scheduled_event_preserves_event_identifier(self):
        with transaction.atomic():
            result = record_activity_event(
                **self.arguments,
                after_commit=True,
            )

            scheduled_event_id = result["event_id"]

        document = self.mock_send.call_args.args[0]

        self.assertEqual(
            document["event_id"],
            scheduled_event_id,
        )

    def test_scheduled_event_preserves_original_data(self):
        with transaction.atomic():
            record_activity_event(
                **self.arguments,
                after_commit=True,
            )

            self.arguments["data"][
                "modified_fields"
            ].append("height")

        document = self.mock_send.call_args.args[0]

        self.assertEqual(
            document["data"]["modified_fields"],
            ["weight"],
        )

    def test_nested_transaction_waits_for_outer_commit(self):
        with transaction.atomic():
            with transaction.atomic():
                record_activity_event(
                    **self.arguments,
                    after_commit=True,
                )

                self.mock_send.assert_not_called()

            self.mock_send.assert_not_called()

        self.mock_send.assert_called_once()

    def test_outer_rollback_discards_nested_event(self):
        with self.assertRaises(RuntimeError):
            with transaction.atomic():
                with transaction.atomic():
                    record_activity_event(
                        **self.arguments,
                        after_commit=True,
                    )

                raise RuntimeError("Outer rollback")

        self.mock_send.assert_not_called()

    def test_nested_rollback_discards_inner_event(self):
        with transaction.atomic():
            try:
                with transaction.atomic():
                    record_activity_event(
                        **self.arguments,
                        after_commit=True,
                    )

                    raise RuntimeError("Inner rollback")

            except RuntimeError:
                pass

            self.mock_send.assert_not_called()

        self.mock_send.assert_not_called()

    def test_delivery_error_does_not_interrupt_commit(self):
        self.mock_send.side_effect = RuntimeError(
            "Delivery failure"
        )

        with transaction.atomic():
            result = record_activity_event(
                **self.arguments,
                after_commit=True,
            )

            self.assertEqual(
                result["code"],
                "activity_event_scheduled",
            )

        self.mock_send.assert_called_once()

    def test_multiple_events_are_delivered_independently(self):
        with transaction.atomic():
            first = record_activity_event(
                **self.arguments,
                after_commit=True,
            )

            second = record_activity_event(
                **self.arguments,
                after_commit=True,
            )

            self.assertNotEqual(
                first["event_id"],
                second["event_id"],
            )

            self.mock_send.assert_not_called()

        self.assertEqual(self.mock_send.call_count, 2)

        delivered_ids = [
            call.args[0]["event_id"]
            for call in self.mock_send.call_args_list
        ]

        self.assertEqual(
            delivered_ids,
            [
                first["event_id"],
                second["event_id"],
            ],
        )
