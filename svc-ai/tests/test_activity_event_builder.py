"""Unit tests for the AI activity event builder."""

import re

from copy import deepcopy
from unittest import TestCase
from uuid import UUID, uuid4

from app.activity.event_builder import build_activity_event
from app.activity.event_catalog import (
    ALLOWED_EVENTS,
    EVENT_CATEGORIES,
)


class ActivityEventBuilderTests(TestCase):

    def setUp(self):
        self.user_id = uuid4()
        self.request_id = uuid4()
        self.conversation_id = str(uuid4())
        self.message_id = "1730000000000-0"

    def processing_data(self, **overrides):
        data = {
            "request_id": self.request_id,
            "processing_mode": "async",
            "user_id": self.user_id,
        }

        data.update(overrides)

        return data

    def build_processing_event(self, **overrides):
        arguments = {
            "event": "food_recognition_started",
            "actor_id": None,
            "data": self.processing_data(),
        }

        arguments.update(overrides)

        return build_activity_event(**arguments)

    def event_cases(self):
        return [
            (
                "food_recognition_started",
                None,
                self.processing_data(),
            ),
            (
                "food_recognition_completed",
                None,
                self.processing_data(),
            ),
            (
                "food_recognition_failed",
                None,
                self.processing_data(
                    error_code="model_error"
                ),
            ),
            (
                "llm_recommendation_started",
                self.user_id,
                self.processing_data(
                    processing_mode="sync"
                ),
            ),
            (
                "llm_recommendation_completed",
                self.user_id,
                self.processing_data(
                    processing_mode="sync"
                ),
            ),
            (
                "llm_recommendation_failed",
                None,
                self.processing_data(
                    error_code="llm_error"
                ),
            ),
            (
                "conversation_memory_cleared",
                self.user_id,
                {
                    "conversation_id": self.conversation_id,
                    "user_id": self.user_id,
                },
            ),
            (
                "llm_guardrail_triggered",
                self.user_id,
                {
                    "request_id": self.request_id,
                    "guardrail_type": "out_of_scope",
                    "model_called": False,
                },
            ),
            (
                "ai_processing_retried",
                None,
                {
                    "message_id": self.message_id,
                    "attempt_number": 2,
                    "request_id": self.request_id,
                },
            ),
            (
                "ai_message_dead_lettered",
                None,
                {
                    "message_id": self.message_id,
                    "attempt_count": 3,
                    "error_code": "max_attempts_exceeded",
                },
            ),
        ]

    # Document structure

    def test_build_all_authorized_events(self):
        cases = self.event_cases()

        self.assertEqual(
            {event for event, _, _ in cases},
            ALLOWED_EVENTS,
        )

        self.assertEqual(len(ALLOWED_EVENTS), 10)

        for event, actor_id, data in cases:
            with self.subTest(event=event):
                document = build_activity_event(
                    event=event,
                    actor_id=actor_id,
                    data=data,
                )

                self.assertEqual(
                    document["event"],
                    event,
                )

                self.assertEqual(
                    document["category"],
                    EVENT_CATEGORIES[event],
                )

                self.assertEqual(
                    document["service"],
                    "svc-ai",
                )

                self.assertEqual(
                    document["actor_id"],
                    str(actor_id)
                    if actor_id is not None
                    else None,
                )

                expected_data = {
                    key: (
                        str(value)
                        if isinstance(value, UUID)
                        else value
                    )
                    for key, value in data.items()
                }

                self.assertEqual(
                    document["data"],
                    expected_data,
                )

                self.assertEqual(
                    document["metadata"],
                    {},
                )

    def test_document_contains_expected_fields(self):
        document = self.build_processing_event()

        self.assertEqual(
            set(document),
            {
                "event_id",
                "event",
                "category",
                "service",
                "timestamp",
                "actor_id",
                "data",
                "metadata",
            },
        )

    def test_event_id_is_uuid_version_four(self):
        document = self.build_processing_event()

        self.assertEqual(
            UUID(document["event_id"]).version,
            4,
        )

    def test_event_identifiers_are_unique(self):
        first = self.build_processing_event()
        second = self.build_processing_event()

        self.assertNotEqual(
            first["event_id"],
            second["event_id"],
        )

    def test_timestamp_uses_utc_milliseconds(self):
        document = self.build_processing_event()

        self.assertIsNotNone(
            re.fullmatch(
                r"\d{4}-\d{2}-\d{2}T"
                r"\d{2}:\d{2}:\d{2}\.\d{3}Z",
                document["timestamp"],
            )
        )

    # Event and data validation

    def test_rejects_unauthorized_events(self):
        for event in (
            "user_registered",
            "food_created",
            "food_recognition_requested",
            None,
            [],
        ):
            with self.subTest(event=event):
                with self.assertRaises(ValueError):
                    self.build_processing_event(
                        event=event
                    )

    def test_rejects_non_object_data(self):
        for data in (None, [], "invalid", 123):
            with self.subTest(data=data):
                with self.assertRaises(ValueError):
                    self.build_processing_event(
                        data=data
                    )

    def test_rejects_missing_required_fields(self):
        optional_fields = {
            "user_id",
        }

        for event, actor_id, data in self.event_cases():
            for field in data:
                if field in optional_fields:
                    continue

                if (
                    event == "ai_processing_retried"
                    and field == "request_id"
                ):
                    continue

                with self.subTest(event=event, field=field):
                    invalid_data = deepcopy(data)
                    invalid_data.pop(field)

                    with self.assertRaises(ValueError):
                        build_activity_event(
                            event=event,
                            actor_id=actor_id,
                            data=invalid_data,
                        )

    def test_rejects_unauthorized_data_fields(self):
        for event, actor_id, data in self.event_cases():
            for field in (
                "prompt",
                "response",
                "image",
                "exception",
                "password",
            ):
                with self.subTest(event=event, field=field):
                    with self.assertRaises(ValueError):
                        build_activity_event(
                            event=event,
                            actor_id=actor_id,
                            data={
                                **data,
                                field: "synthetic-value",
                            },
                        )

    def test_uuid_identifiers_are_normalized(self):
        document = self.build_processing_event(
            actor_id=str(self.user_id).upper(),
            data={
                "request_id": str(self.request_id).upper(),
                "processing_mode": "sync",
                "user_id": self.user_id,
            },
        )

        self.assertEqual(
            document["actor_id"],
            str(self.user_id),
        )

        self.assertEqual(
            document["data"]["request_id"],
            str(self.request_id),
        )

    def test_rejects_invalid_uuid_identifiers(self):
        for field in ("request_id", "user_id"):
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    self.build_processing_event(
                        data=self.processing_data(
                            **{field: "invalid-uuid"}
                        )
                    )

    # Processing mode and actor validation

    def test_accepts_synchronous_processing(self):
        document = self.build_processing_event(
            actor_id=self.user_id,
            data=self.processing_data(
                processing_mode="sync"
            ),
        )

        self.assertEqual(
            document["actor_id"],
            str(self.user_id),
        )

        self.assertEqual(
            document["data"]["processing_mode"],
            "sync",
        )

    def test_accepts_asynchronous_processing(self):
        document = self.build_processing_event()

        self.assertIsNone(document["actor_id"])

        self.assertEqual(
            document["data"]["processing_mode"],
            "async",
        )

    def test_rejects_invalid_processing_modes(self):
        for mode in ("worker", "SYNC", None, [], 1):
            with self.subTest(mode=mode):
                with self.assertRaises(ValueError):
                    self.build_processing_event(
                        data=self.processing_data(
                            processing_mode=mode
                        )
                    )

    def test_rejects_authenticated_actor_in_async_processing(self):
        with self.assertRaises(ValueError):
            self.build_processing_event(
                actor_id=self.user_id
            )

    def test_rejects_actor_user_mismatch(self):
        with self.assertRaises(ValueError):
            self.build_processing_event(
                actor_id=uuid4(),
                data=self.processing_data(
                    processing_mode="sync"
                ),
            )

    def test_rejects_invalid_actor_uuid(self):
        with self.assertRaises(ValueError):
            self.build_processing_event(
                actor_id="invalid-uuid",
                data=self.processing_data(
                    processing_mode="sync"
                ),
            )

    def test_processing_user_id_is_optional(self):
        document = self.build_processing_event(
            data={
                "request_id": self.request_id,
                "processing_mode": "async",
            }
        )

        self.assertNotIn(
            "user_id",
            document["data"],
        )

    # Error codes

    def test_accepts_authorized_processing_error_codes(self):
        cases = {
            "food_recognition_failed": (
                "missing_image_reference",
                "image_load_failed",
                "model_error",
                "unexpected_error",
            ),
            "llm_recommendation_failed": (
                "missing_prompt",
                "llm_service_error",
                "llm_error",
                "unexpected_error",
            ),
        }

        for event, codes in cases.items():
            for code in codes:
                with self.subTest(event=event, code=code):
                    document = self.build_processing_event(
                        event=event,
                        data=self.processing_data(
                            error_code=code
                        ),
                    )

                    self.assertEqual(
                        document["data"]["error_code"],
                        code,
                    )

    def test_rejects_unauthorized_error_codes(self):
        for event, code in (
            ("food_recognition_failed", "llm_error"),
            ("llm_recommendation_failed", "model_error"),
            ("food_recognition_failed", "raw exception"),
        ):
            with self.subTest(event=event, code=code):
                with self.assertRaises(ValueError):
                    self.build_processing_event(
                        event=event,
                        data=self.processing_data(
                            error_code=code
                        ),
                    )

    # Conversation management

    def test_accepts_valid_conversation_identifiers(self):
        for conversation_id in (
            self.conversation_id,
            "conversation_123",
            "Conversation-ABC",
            "a" * 128,
        ):
            with self.subTest(conversation_id=conversation_id):
                document = build_activity_event(
                    event="conversation_memory_cleared",
                    actor_id=self.user_id,
                    data={
                        "conversation_id": conversation_id,
                        "user_id": self.user_id,
                    },
                )

                self.assertEqual(
                    document["data"]["conversation_id"],
                    conversation_id,
                )

    def test_rejects_invalid_conversation_identifiers(self):
        for conversation_id in (
            "",
            "a" * 129,
            "invalid conversation",
            "../conversation",
            "_conversation",
            None,
        ):
            with self.subTest(conversation_id=conversation_id):
                with self.assertRaises(ValueError):
                    build_activity_event(
                        event="conversation_memory_cleared",
                        actor_id=None,
                        data={
                            "conversation_id": conversation_id,
                        },
                    )

    def test_accepts_authorized_guardrail_types(self):
        for guardrail_type in (
            "medical_diagnosis_redirect",
            "out_of_scope",
        ):
            with self.subTest(guardrail_type=guardrail_type):
                document = build_activity_event(
                    event="llm_guardrail_triggered",
                    actor_id=None,
                    data={
                        "request_id": self.request_id,
                        "guardrail_type": guardrail_type,
                        "model_called": False,
                    },
                )

                self.assertEqual(
                    document["data"]["guardrail_type"],
                    guardrail_type,
                )

    def test_rejects_unauthorized_guardrail_type(self):
        with self.assertRaises(ValueError):
            build_activity_event(
                event="llm_guardrail_triggered",
                actor_id=None,
                data={
                    "request_id": self.request_id,
                    "guardrail_type": "unknown_guardrail",
                    "model_called": False,
                },
            )

    def test_guardrail_requires_model_called_false(self):
        for value in (True, None, 0, "false"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    build_activity_event(
                        event="llm_guardrail_triggered",
                        actor_id=None,
                        data={
                            "request_id": self.request_id,
                            "guardrail_type": "out_of_scope",
                            "model_called": value,
                        },
                    )

    # Worker operations

    def test_worker_events_require_null_actor(self):
        for event, _, data in self.event_cases():
            if event not in (
                "ai_processing_retried",
                "ai_message_dead_lettered",
            ):
                continue

            with self.subTest(event=event):
                with self.assertRaises(ValueError):
                    build_activity_event(
                        event=event,
                        actor_id=self.user_id,
                        data=data,
                    )

    def test_rejects_invalid_message_identifiers(self):
        for message_id in (
            "",
            "invalid-id",
            "123",
            "123-abc",
            "1" * 64 + "-0",
            None,
        ):
            with self.subTest(message_id=message_id):
                with self.assertRaises(ValueError):
                    build_activity_event(
                        event="ai_processing_retried",
                        actor_id=None,
                        data={
                            "message_id": message_id,
                            "attempt_number": 2,
                        },
                    )

    def test_accepts_valid_retry_attempt_boundaries(self):
        for attempt in (2, 2147483647):
            with self.subTest(attempt=attempt):
                document = build_activity_event(
                    event="ai_processing_retried",
                    actor_id=None,
                    data={
                        "message_id": self.message_id,
                        "attempt_number": attempt,
                    },
                )

                self.assertEqual(
                    document["data"]["attempt_number"],
                    attempt,
                )

    def test_rejects_invalid_retry_attempts(self):
        for attempt in (
            -1,
            0,
            1,
            True,
            2.5,
            "2",
            2147483648,
        ):
            with self.subTest(attempt=attempt):
                with self.assertRaises(ValueError):
                    build_activity_event(
                        event="ai_processing_retried",
                        actor_id=None,
                        data={
                            "message_id": self.message_id,
                            "attempt_number": attempt,
                        },
                    )

    def test_accepts_authorized_dead_letter_error_codes(self):
        for code in (
            "invalid_message",
            "max_attempts_exceeded",
            "processing_error",
        ):
            with self.subTest(code=code):
                document = build_activity_event(
                    event="ai_message_dead_lettered",
                    actor_id=None,
                    data={
                        "message_id": self.message_id,
                        "attempt_count": 3,
                        "error_code": code,
                    },
                )

                self.assertEqual(
                    document["data"]["error_code"],
                    code,
                )

    def test_accepts_dead_letter_attempt_boundaries(self):
        for attempt in (0, 2147483647):
            with self.subTest(attempt=attempt):
                document = build_activity_event(
                    event="ai_message_dead_lettered",
                    actor_id=None,
                    data={
                        "message_id": self.message_id,
                        "attempt_count": attempt,
                        "error_code": "invalid_message",
                    },
                )

                self.assertEqual(
                    document["data"]["attempt_count"],
                    attempt,
                )

    def test_rejects_invalid_dead_letter_attempts(self):
        for attempt in (
            -1,
            True,
            1.5,
            "3",
            2147483648,
        ):
            with self.subTest(attempt=attempt):
                with self.assertRaises(ValueError):
                    build_activity_event(
                        event="ai_message_dead_lettered",
                        actor_id=None,
                        data={
                            "message_id": self.message_id,
                            "attempt_count": attempt,
                            "error_code": "processing_error",
                        },
                    )

    # Metadata validation

    def test_accepts_authorized_metadata(self):
        correlation_id = uuid4()
        source_event_id = uuid4()

        document = self.build_processing_event(
            metadata={
                "correlation_id": correlation_id,
                "source_event_id": source_event_id,
                "duration_ms": 250,
            }
        )

        self.assertEqual(
            document["metadata"],
            {
                "correlation_id": str(correlation_id),
                "source_event_id": str(source_event_id),
                "duration_ms": 250,
            },
        )

    def test_rejects_unauthorized_metadata(self):
        for field in ("prompt", "response", "authorization"):
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    self.build_processing_event(
                        metadata={
                            field: "synthetic-value",
                        }
                    )

    def test_rejects_non_object_metadata(self):
        for metadata in ([], "invalid", 123):
            with self.subTest(metadata=metadata):
                with self.assertRaises(ValueError):
                    self.build_processing_event(
                        metadata=metadata
                    )

    def test_rejects_invalid_metadata_identifiers(self):
        for field in (
            "correlation_id",
            "source_event_id",
        ):
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    self.build_processing_event(
                        metadata={
                            field: "invalid-uuid",
                        }
                    )

    def test_rejects_invalid_duration_values(self):
        for duration in (
            -1,
            True,
            1.5,
            "100",
            9007199254740992,
        ):
            with self.subTest(duration=duration):
                with self.assertRaises(ValueError):
                    self.build_processing_event(
                        metadata={
                            "duration_ms": duration,
                        }
                    )

    def test_accepts_duration_boundaries(self):
        for duration in (0, 9007199254740991):
            with self.subTest(duration=duration):
                document = self.build_processing_event(
                    metadata={
                        "duration_ms": duration,
                    }
                )

                self.assertEqual(
                    document["metadata"]["duration_ms"],
                    duration,
                )

    def test_does_not_modify_original_input(self):
        data = self.processing_data()

        metadata = {
            "correlation_id": uuid4(),
            "duration_ms": 100,
        }

        original_data = deepcopy(data)
        original_metadata = deepcopy(metadata)

        self.build_processing_event(
            data=data,
            metadata=metadata,
        )

        self.assertEqual(data, original_data)
        self.assertEqual(metadata, original_metadata)