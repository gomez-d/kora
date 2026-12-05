
import json
from unittest.mock import MagicMock, Mock, patch

from app.messaging.consumer import (
    EventConsumer,
    RENEW_PENDING_MESSAGE_SCRIPT,
)
from app.messaging.contracts import (
    AI_REQUESTS_STREAM,
    AI_DEAD_LETTER_STREAM,
)
from app.messaging.handlers import HandlerRegistry


def build_valid_event():
    return {
        "event_id": "event-001",
        "event_type": "ai.processing.requested",
        "timestamp": "2026-11-28T18:00:00Z",
        "data": {
            "request_id": "request-001",
            "user_id": "user-001",
            "operation": "food_recognition",
            "payload": {
                "image_reference": "storage://images/test.jpg",
            },
        },
    }


def build_consumer(handler=None, redis_client=None):
    return EventConsumer(
        redis_client=redis_client or MagicMock(),
        handler=handler or Mock(),
    )


def test_process_message_successfully():
    redis_client = MagicMock()
    handler = Mock()
    consumer = build_consumer(handler, redis_client)

    event = build_valid_event()
    event["data"]["operation"] = "unknown_operation"

    with patch.object(consumer, "_heartbeat"):
        consumer.process_message(
            "1-0",
            {"message": json.dumps(event)},
        )

    handler.assert_called_once_with(event)

    pipeline = redis_client.pipeline.return_value

    redis_client.pipeline.assert_called_once_with(transaction=True)

    pipeline.xack.assert_called_once_with(
        AI_REQUESTS_STREAM,
        "ai-workers",
        "1-0",
    )

    pipeline.delete.assert_called_once_with(
        "ai:requests:retries:1-0"
    )

    pipeline.execute.assert_called_once()


def test_invalid_message_moves_to_dead_letter():
    redis_client = MagicMock()
    handler = Mock()
    consumer = build_consumer(handler, redis_client)

    consumer.process_message(
        "2-0",
        {"message": "{invalid-json"},
    )

    handler.assert_not_called()

    pipeline = redis_client.pipeline.return_value

    pipeline.xadd.assert_called_once()

    assert pipeline.xadd.call_args.args[0] == AI_DEAD_LETTER_STREAM

    pipeline.xack.assert_called_once_with(
        AI_REQUESTS_STREAM,
        "ai-workers",
        "2-0",
    )

    pipeline.execute.assert_called_once()


def test_processing_failure_increments_retry_counter():
    redis_client = MagicMock()
    handler = Mock(side_effect=RuntimeError("Processing failed"))
    redis_client.incr.return_value = 1

    consumer = build_consumer(handler, redis_client)

    with patch.object(consumer, "_heartbeat"):
        consumer.process_message(
            "3-0",
            {"message": json.dumps(build_valid_event())},
        )

    redis_client.incr.assert_called_once_with(
        "ai:requests:retries:3-0"
    )

    redis_client.xack.assert_not_called()


def test_maximum_retries_moves_message_to_dead_letter():
    redis_client = MagicMock()
    handler = Mock(side_effect=RuntimeError("Processing failed"))
    redis_client.incr.return_value = 3

    consumer = build_consumer(handler, redis_client)

    with patch.object(consumer, "_heartbeat"):
        consumer.process_message(
            "4-0",
            {"message": json.dumps(build_valid_event())},
        )

    pipeline = redis_client.pipeline.return_value

    pipeline.xadd.assert_called_once()

    assert pipeline.xadd.call_args.args[0] == AI_DEAD_LETTER_STREAM

    pipeline.xack.assert_called_once_with(
        AI_REQUESTS_STREAM,
        "ai-workers",
        "4-0",
    )

    pipeline.execute.assert_called_once()


def test_recovery_moves_exhausted_message_to_dead_letter():
    redis_client = MagicMock()
    handler = Mock()
    consumer = build_consumer(handler, redis_client)

    fields = {"message": json.dumps(build_valid_event())}

    redis_client.xautoclaim.return_value = (
        "0-0",
        [("5-0", fields)],
        [],
    )

    redis_client.get.return_value = "3"

    consumer.recover_pending_messages()

    redis_client.xautoclaim.assert_called_once_with(
        name=AI_REQUESTS_STREAM,
        groupname="ai-workers",
        consumername=consumer.consumer,
        min_idle_time=consumer.min_idle_time,
        start_id="0-0",
        count=consumer.batch_size,
    )

    handler.assert_not_called()

    pipeline = redis_client.pipeline.return_value

    pipeline.xadd.assert_called_once()

    pipeline.xack.assert_called_once_with(
        AI_REQUESTS_STREAM,
        "ai-workers",
        "5-0",
    )

    pipeline.execute.assert_called_once()


def test_recovery_updates_cursor():
    redis_client = MagicMock()
    consumer = build_consumer(redis_client=redis_client)

    redis_client.xautoclaim.return_value = (
        "10-0",
        [],
        [],
    )

    consumer.recover_pending_messages()

    assert consumer.pending_cursor == "10-0"


def test_unregistered_handler_keeps_message_pending():
    redis_client = MagicMock()
    registry = HandlerRegistry()

    consumer = build_consumer(
        handler=registry.dispatch,
        redis_client=redis_client,
    )

    event = build_valid_event()

    # Use an operation that is not registered.
    event["data"]["operation"] = "unknown_operation"

    with patch.object(consumer, "_heartbeat"):
        consumer.process_message(
            "6-0",
            {"message": json.dumps(event)},
        )

    redis_client.incr.assert_not_called()
    redis_client.xack.assert_not_called()
    redis_client.pipeline.assert_not_called()


def test_heartbeat_renews_message_activity():
    redis_client = MagicMock()
    redis_client.eval.return_value = 1

    consumer = build_consumer(redis_client=redis_client)

    stop_event = MagicMock()
    stop_event.wait.side_effect = [False, True]

    consumer._heartbeat("7-0", stop_event)

    redis_client.eval.assert_called_once_with(
        RENEW_PENDING_MESSAGE_SCRIPT,
        1,
        AI_REQUESTS_STREAM,
        "ai-workers",
        "7-0",
        consumer.consumer,
    )


def test_heartbeat_stops_when_message_ownership_is_lost():
    redis_client = MagicMock()
    redis_client.eval.return_value = 0

    consumer = build_consumer(redis_client=redis_client)

    stop_event = MagicMock()
    stop_event.wait.return_value = False

    consumer._heartbeat("8-0", stop_event)

    redis_client.eval.assert_called_once()


def test_run_receives_and_processes_event():
    redis_client = MagicMock()
    handler = Mock()
    consumer = build_consumer(handler, redis_client)

    event = build_valid_event()
    fields = {"message": json.dumps(event)}

    consumer.create_consumer_group = Mock()
    consumer.recover_pending_messages = Mock()

    redis_client.xreadgroup.side_effect = [
        [(AI_REQUESTS_STREAM, [("9-0", fields)])],
        KeyboardInterrupt,
    ]

    with patch.object(consumer, "_heartbeat"):
        try:
            consumer.run()
        except KeyboardInterrupt:
            pass

    handler.assert_called_once_with(event)

    assert redis_client.xreadgroup.call_count == 2

    pipeline = redis_client.pipeline.return_value

    pipeline.xack.assert_called_once_with(
        AI_REQUESTS_STREAM,
        "ai-workers",
        "9-0",
    )


def test_run_continues_after_unexpected_error():
    redis_client = MagicMock()
    consumer = build_consumer(redis_client=redis_client)

    consumer.create_consumer_group = Mock()
    consumer.recover_pending_messages = Mock()

    consumer.process_message = Mock(
        side_effect=[
            RuntimeError("Unexpected processing error"),
            None,
        ]
    )

    first_message = ("10-0", {"message": "first"})
    second_message = ("11-0", {"message": "second"})

    redis_client.xreadgroup.side_effect = [
        [(AI_REQUESTS_STREAM, [first_message])],
        [(AI_REQUESTS_STREAM, [second_message])],
        KeyboardInterrupt,
    ]

    with patch("app.messaging.consumer.time.sleep"):
        try:
            consumer.run()
        except KeyboardInterrupt:
            pass

    assert consumer.process_message.call_count == 2

    consumer.process_message.assert_any_call(
        "10-0",
        {"message": "first"},
    )

    consumer.process_message.assert_any_call(
        "11-0",
        {"message": "second"},
    )

    assert redis_client.xreadgroup.call_count == 3
