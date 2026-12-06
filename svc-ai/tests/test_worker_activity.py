"""Test activity integration in asynchronous worker operations."""

import json
import unittest

from unittest.mock import Mock, patch
from uuid import uuid4

import redis

from app.messaging.consumer import EventConsumer
from app.messaging.handlers import HandlerNotRegisteredError


class WorkerActivityTests(unittest.TestCase):
    """Test retry and dead-letter activity events."""

    def setUp(self):
        self.user_id = str(uuid4())
        self.request_id = str(uuid4())
        self.source_event_id = str(uuid4())
        self.message_id = "1796106240000-0"

        self.redis = Mock()
        self.handler = Mock()

        self.pipeline = self.redis.pipeline.return_value

        self.pipeline.execute.return_value = [
            1,
            1,
            1,
        ]

        self.consumer = EventConsumer(
            redis_client=self.redis,
            handler=self.handler,
            consumer="test-worker",
            max_retries=3,
        )

        self.event = {
            "event_id": self.source_event_id,
            "event_type": "ai.processing.requested",
            "timestamp": "2026-12-03T12:00:00Z",
            "data": {
                "request_id": self.request_id,
                "user_id": self.user_id,
                "operation": "llm_recommendation",
                "payload": {
                    "prompt": "Synthetic nutritional request.",
                },
            },
        }

        self.fields = {
            "message": json.dumps(self.event),
        }

        self.activity = self.start_patch(
            "app.messaging.consumer.record_activity_event"
        )

        self.validator = self.start_patch(
            "app.messaging.consumer.validate_event"
        )

        self.start_patch(
            "app.messaging.consumer.threading.Thread"
        )

    def start_patch(self, target):
        patcher = patch(target)
        result = patcher.start()

        self.addCleanup(patcher.stop)

        return result

    def configure_counters(self, executions=1, failures=0):
        execution_key = self.consumer._execution_key(
            self.message_id
        )

        retry_key = self.consumer._retry_key(
            self.message_id
        )

        def increment(key):
            if key == execution_key:
                return executions

            if key == retry_key:
                return failures

            raise AssertionError("Unexpected Redis counter.")

        self.redis.incr.side_effect = increment

    def configure_dead_letter_result(self):
        self.pipeline.execute.return_value = [
            "1796106241000-0",
            1,
            1,
            1,
        ]

    def test_first_execution_does_not_record_retry(self):
        self.configure_counters(executions=1)

        self.consumer.process_message(
            self.message_id,
            self.fields,
        )

        self.handler.assert_called_once_with(
            self.event
        )

        self.activity.assert_not_called()

    def test_second_execution_records_retry(self):
        self.configure_counters(executions=2)

        self.consumer.process_message(
            self.message_id,
            self.fields,
        )

        self.handler.assert_called_once_with(
            self.event
        )

        self.activity.assert_called_once_with(
            event="ai_processing_retried",
            actor_id=None,
            data={
                "message_id": self.message_id,
                "attempt_number": 2,
                "request_id": self.request_id,
            },
            metadata={
                "source_event_id": self.source_event_id,
            },
        )

    def test_third_execution_records_correct_attempt(self):
        self.configure_counters(executions=3)

        self.consumer.process_message(
            self.message_id,
            self.fields,
        )

        arguments = self.activity.call_args.kwargs

        self.assertEqual(
            arguments["data"]["attempt_number"],
            3,
        )

        self.activity.assert_called_once()
        self.handler.assert_called_once()

    def test_successful_processing_removes_counters(self):
        self.configure_counters(executions=1)

        self.consumer.process_message(
            self.message_id,
            self.fields,
        )

        self.pipeline.delete.assert_any_call(
            self.consumer._retry_key(self.message_id)
        )

        self.pipeline.delete.assert_any_call(
            self.consumer._execution_key(self.message_id)
        )

        self.pipeline.xack.assert_called_once_with(
            self.consumer.stream,
            self.consumer.group,
            self.message_id,
        )

    def test_recovery_without_execution_does_not_record_retry(self):
        self.redis.get.return_value = 3

        self.redis.xautoclaim.return_value = (
            "0-0",
            [
                (
                    self.message_id,
                    self.fields,
                ),
            ],
            [],
        )

        self.configure_dead_letter_result()

        self.consumer.recover_pending_messages()

        self.handler.assert_not_called()
        self.redis.incr.assert_not_called()

        self.activity.assert_called_once_with(
            event="ai_message_dead_lettered",
            actor_id=None,
            data={
                "message_id": self.message_id,
                "attempt_count": 3,
                "error_code": "max_attempts_exceeded",
            },
        )

    def test_invalid_message_is_sent_to_dead_letter(self):
        self.configure_dead_letter_result()

        fields = {
            "message": "invalid-json",
        }

        self.consumer.process_message(
            self.message_id,
            fields,
        )

        self.handler.assert_not_called()
        self.redis.incr.assert_not_called()

        self.activity.assert_called_once_with(
            event="ai_message_dead_lettered",
            actor_id=None,
            data={
                "message_id": self.message_id,
                "attempt_count": 0,
                "error_code": "invalid_message",
            },
        )

    def test_processing_failure_below_retry_limit(self):
        self.configure_counters(
            executions=1,
            failures=1,
        )

        self.handler.side_effect = RuntimeError(
            "Synthetic processing error."
        )

        self.consumer.process_message(
            self.message_id,
            self.fields,
        )

        self.pipeline.xadd.assert_not_called()
        self.pipeline.xack.assert_not_called()
        self.activity.assert_not_called()

        self.redis.incr.assert_any_call(
            self.consumer._retry_key(self.message_id)
        )

    def test_maximum_attempts_records_retry_and_dead_letter(self):
        self.configure_counters(
            executions=3,
            failures=3,
        )

        self.configure_dead_letter_result()

        self.handler.side_effect = RuntimeError(
            "Synthetic processing error."
        )

        self.consumer.process_message(
            self.message_id,
            self.fields,
        )

        events = [
            call.kwargs["event"]
            for call in self.activity.call_args_list
        ]

        self.assertEqual(
            events,
            [
                "ai_processing_retried",
                "ai_message_dead_lettered",
            ],
        )

        dead_letter = self.activity.call_args.kwargs

        self.assertEqual(
            dead_letter["data"]["attempt_count"],
            3,
        )

        self.assertEqual(
            dead_letter["data"]["error_code"],
            "max_attempts_exceeded",
        )

    def test_dead_letter_removes_both_counters(self):
        self.configure_dead_letter_result()

        self.consumer.move_to_dead_letter(
            self.message_id,
            self.fields,
            "Synthetic processing error.",
            attempts=3,
        )

        self.pipeline.delete.assert_any_call(
            self.consumer._retry_key(self.message_id)
        )

        self.pipeline.delete.assert_any_call(
            self.consumer._execution_key(self.message_id)
        )

        self.activity.assert_called_once()

    def test_unconfirmed_dead_letter_does_not_record_activity(self):
        self.pipeline.execute.return_value = [
            "1796106241000-0",
            0,
            1,
            1,
        ]

        self.consumer.move_to_dead_letter(
            self.message_id,
            self.fields,
            "Synthetic processing error.",
            attempts=3,
        )

        self.activity.assert_not_called()

    def test_dead_letter_transaction_failure(self):
        self.pipeline.execute.side_effect = redis.RedisError(
            "Synthetic Redis transaction error."
        )

        with self.assertRaises(redis.RedisError):
            self.consumer.move_to_dead_letter(
                self.message_id,
                self.fields,
                "Synthetic processing error.",
                attempts=3,
            )

        self.activity.assert_not_called()

    def test_redis_processing_error_preserves_retry_policy(self):
        self.configure_counters(executions=1)

        self.handler.side_effect = redis.RedisError(
            "Synthetic Redis error."
        )

        with self.assertRaises(redis.RedisError):
            self.consumer.process_message(
                self.message_id,
                self.fields,
            )

        self.redis.incr.assert_called_once_with(
            self.consumer._execution_key(self.message_id)
        )

        self.pipeline.xack.assert_not_called()
        self.activity.assert_not_called()

    def test_missing_handler_preserves_retry_policy(self):
        self.configure_counters(executions=1)

        self.handler.side_effect = HandlerNotRegisteredError(
            "Synthetic missing handler."
        )

        self.consumer.process_message(
            self.message_id,
            self.fields,
        )

        self.redis.incr.assert_called_once_with(
            self.consumer._execution_key(self.message_id)
        )

        self.pipeline.xack.assert_not_called()
        self.activity.assert_not_called()

    def test_execution_counter_failure_is_non_blocking(self):
        self.redis.incr.side_effect = redis.RedisError(
            "Synthetic execution counter error."
        )

        self.consumer.process_message(
            self.message_id,
            self.fields,
        )

        self.handler.assert_called_once_with(
            self.event
        )

        self.activity.assert_not_called()

    def test_retry_activity_failure_is_non_blocking(self):
        self.configure_counters(executions=2)

        self.activity.side_effect = RuntimeError(
            "Synthetic activity delivery error."
        )

        self.consumer.process_message(
            self.message_id,
            self.fields,
        )

        self.handler.assert_called_once()
        self.pipeline.xack.assert_called_once()
        self.activity.assert_called_once()

    def test_dead_letter_activity_failure_is_non_blocking(self):
        self.configure_dead_letter_result()

        self.activity.side_effect = RuntimeError(
            "Synthetic activity delivery error."
        )

        self.consumer.move_to_dead_letter(
            self.message_id,
            self.fields,
            "Synthetic processing error.",
            attempts=3,
        )

        self.pipeline.execute.assert_called_once()
        self.activity.assert_called_once()


if __name__ == "__main__":
    unittest.main()