import json
import logging
import os
import socket
import threading
import time
from datetime import datetime, timezone

import redis

from app.messaging.contracts import (
    AI_REQUESTS_STREAM,
    AI_DEAD_LETTER_STREAM,
    validate_event,
)
from app.messaging.handlers import HandlerNotRegisteredError


logger = logging.getLogger(__name__)


RENEW_PENDING_MESSAGE_SCRIPT = """
local pending = redis.call(
    "XPENDING",
    KEYS[1],
    ARGV[1],
    ARGV[2],
    ARGV[2],
    1
)

if #pending == 0 then
    return 0
end

if pending[1][2] ~= ARGV[3] then
    return 0
end

redis.call(
    "XCLAIM",
    KEYS[1],
    ARGV[1],
    ARGV[3],
    0,
    ARGV[2],
    "IDLE",
    0,
    "JUSTID"
)

return 1
"""


class EventConsumer:
    def __init__(
        self,
        redis_client,
        handler,
        stream=AI_REQUESTS_STREAM,
        group="ai-workers",
        consumer=None,
        max_retries=3,
        block_ms=5000,
        batch_size=10,
        min_idle_time=60000,
    ):
        self.redis = redis_client
        self.handler = handler
        self.stream = stream
        self.group = group
        self.consumer = consumer or (
            f"{socket.gethostname()}-{os.getpid()}"
        )

        if not isinstance(max_retries, int) or isinstance(max_retries, bool) or max_retries < 1:
            raise ValueError("max_retries must be a positive integer.")

        if not isinstance(min_idle_time, int) or min_idle_time <= 0:
            raise ValueError("min_idle_time must be a positive integer.")

        if not isinstance(batch_size, int) or batch_size < 1:
            raise ValueError("batch_size must be a positive integer.")

        self.max_retries = max_retries
        self.block_ms = block_ms
        self.batch_size = batch_size
        self.min_idle_time = min_idle_time
        self.heartbeat_interval = max(
            1.0,
            min_idle_time / 3000,
        )

        self.pending_cursor = "0-0"

    def create_consumer_group(self):
        try:
            self.redis.xgroup_create(
                name=self.stream,
                groupname=self.group,
                id="0",
                mkstream=True,
            )

            logger.info(
                "Consumer group '%s' created for stream '%s'.",
                self.group,
                self.stream,
            )

        except redis.ResponseError as exc:
            if "BUSYGROUP" in str(exc):
                logger.info(
                    "Consumer group '%s' already exists.",
                    self.group,
                )
                return

            raise

    def run(self):
        logger.info(
            "Starting event consumer. Stream: %s, consumer: %s",
            self.stream,
            self.consumer,
        )

        group_ready = False

        while True:
            try:
                if not group_ready:
                    self.create_consumer_group()
                    group_ready = True

                self.recover_pending_messages()

                messages = self.redis.xreadgroup(
                    groupname=self.group,
                    consumername=self.consumer,
                    streams={self.stream: ">"},
                    count=self.batch_size,
                    block=self.block_ms,
                )

                for _, entries in messages:
                    for message_id, fields in entries:
                        self.process_message(message_id, fields)

            except redis.RedisError:
                group_ready = False

                logger.exception(
                    "Redis connection error. Retrying in 5 seconds."
                )

                time.sleep(5)

            except Exception:
                logger.exception(
                    "Unexpected consumer error. Retrying in 2 seconds."
                )

                time.sleep(2)

    def recover_pending_messages(self):
        result = self.redis.xautoclaim(
            name=self.stream,
            groupname=self.group,
            consumername=self.consumer,
            min_idle_time=self.min_idle_time,
            start_id=self.pending_cursor,
            count=self.batch_size,
        )

        next_cursor, messages, _ = result
        self.pending_cursor = next_cursor

        for message_id, fields in messages:
            retry_key = self._retry_key(message_id)
            attempts = int(self.redis.get(retry_key) or 0)

            logger.info(
                "Recovered pending message: %s. Attempts: %s/%s.",
                message_id,
                attempts,
                self.max_retries,
            )

            if attempts >= self.max_retries:
                self.move_to_dead_letter(
                    message_id,
                    fields,
                    "Maximum processing attempts exceeded.",
                    attempts,
                )
                continue

            self.process_message(message_id, fields)

    def process_message(self, message_id, fields):
        try:
            raw_message = fields.get("message")

            if not raw_message:
                raise ValueError("Message payload is missing.")

            event = json.loads(raw_message)
            validate_event(event)

        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            logger.error(
                "Invalid message %s: %s",
                message_id,
                exc,
            )

            self.move_to_dead_letter(
                message_id,
                fields,
                str(exc),
                attempts=0,
            )
            return

        logger.info(
            "Processing event %s. Type: %s",
            message_id,
            event["event_type"],
        )

        stop_heartbeat = threading.Event()

        heartbeat_thread = threading.Thread(
            target=self._heartbeat,
            args=(message_id, stop_heartbeat),
            daemon=True,
        )

        heartbeat_thread.start()

        try:
            self.handler(event)

        except redis.RedisError:
            logger.exception(
                "Redis error while processing message %s. "
                "Message remains pending.",
                message_id,
            )
            raise

        except HandlerNotRegisteredError as exc:
            logger.warning(
                "No handler available for message %s: %s. "
                "Message remains pending.",
                message_id,
                exc,
            )
            return

        except Exception as exc:
            retry_key = self._retry_key(message_id)
            attempts = self.redis.incr(retry_key)

            logger.exception(
                "Error processing message %s. Attempt %s/%s.",
                message_id,
                attempts,
                self.max_retries,
            )

            if attempts >= self.max_retries:
                self.move_to_dead_letter(
                    message_id,
                    fields,
                    str(exc),
                    attempts,
                )

            return

        finally:
            stop_heartbeat.set()
            heartbeat_thread.join(
                timeout=self.heartbeat_interval + 1
            )

        pipeline = self.redis.pipeline(transaction=True)

        pipeline.xack(
            self.stream,
            self.group,
            message_id,
        )

        pipeline.delete(
            self._retry_key(message_id)
        )

        pipeline.execute()

        logger.info(
            "Event %s processed successfully.",
            message_id,
        )

    def _heartbeat(self, message_id, stop_event):
        while not stop_event.wait(self.heartbeat_interval):
            try:
                renewed = self.redis.eval(
                    RENEW_PENDING_MESSAGE_SCRIPT,
                    1,
                    self.stream,
                    self.group,
                    message_id,
                    self.consumer,
                )

                if not renewed:
                    logger.warning(
                        "Could not renew message %s. "
                        "Consumer ownership may have changed.",
                        message_id,
                    )
                    return

                logger.debug(
                    "Message %s heartbeat renewed.",
                    message_id,
                )

            except redis.RedisError:
                logger.exception(
                    "Heartbeat failed for message %s.",
                    message_id,
                )

    def move_to_dead_letter(
        self,
        message_id,
        fields,
        error,
        attempts,
    ):
        dead_letter_data = {
            "source_stream": self.stream,
            "source_message_id": message_id,
            "original_message": json.dumps(fields),
            "error": error,
            "attempts": str(attempts),
            "failed_at": datetime.now(
                timezone.utc
            ).isoformat(),
        }

        pipeline = self.redis.pipeline(transaction=True)

        pipeline.xadd(
            AI_DEAD_LETTER_STREAM,
            dead_letter_data,
        )

        pipeline.xack(
            self.stream,
            self.group,
            message_id,
        )

        pipeline.delete(
            self._retry_key(message_id)
        )

        pipeline.execute()

        logger.error(
            "Message %s moved to dead-letter stream.",
            message_id,
        )

    def _retry_key(self, message_id):
        return f"ai:requests:retries:{message_id}"
