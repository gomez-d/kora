"""Unit tests for the Business activity event builder."""

import re

from copy import deepcopy
from unittest import TestCase
from uuid import UUID, uuid4

from activity.event_builder import build_activity_event
from activity.event_catalog import (
    ALLOWED_EVENTS,
    EVENT_CATEGORIES,
)


class ActivityEventBuilderTests(TestCase):

    def setUp(self):
        self.user_id = uuid4()
        self.actor_id = uuid4()
        self.profile_id = uuid4()
        self.category_id = uuid4()
        self.food_id = uuid4()
        self.consumption_id = uuid4()
        self.request_id = uuid4()

    def build_profile_updated_event(self, **overrides):
        """Build a valid nutritional profile update event."""

        arguments = {
            "event": "nutritional_profile_updated",
            "actor_id": self.user_id,
            "data": {
                "user_id": self.user_id,
                "profile_id": self.profile_id,
                "modified_fields": ["weight"],
            },
        }

        arguments.update(overrides)

        return build_activity_event(**arguments)

    def event_cases(self):
        """Return valid data for all authorized Business events."""

        return [
            (
                "nutritional_profile_created",
                self.user_id,
                {
                    "user_id": self.user_id,
                    "profile_id": self.profile_id,
                },
            ),
            (
                "nutritional_profile_updated",
                self.user_id,
                {
                    "user_id": self.user_id,
                    "profile_id": self.profile_id,
                    "modified_fields": ["weight"],
                },
            ),
            (
                "food_category_created",
                self.actor_id,
                {"category_id": self.category_id},
            ),
            (
                "food_created",
                self.actor_id,
                {"food_id": self.food_id},
            ),
            (
                "food_updated",
                self.actor_id,
                {
                    "food_id": self.food_id,
                    "modified_fields": ["name"],
                },
            ),
            (
                "food_deleted",
                self.actor_id,
                {"food_id": self.food_id},
            ),
            (
                "consumption_created",
                self.user_id,
                {
                    "user_id": self.user_id,
                    "consumption_id": self.consumption_id,
                },
            ),
            (
                "consumption_updated",
                self.user_id,
                {
                    "user_id": self.user_id,
                    "consumption_id": self.consumption_id,
                    "modified_fields": ["notes"],
                },
            ),
            (
                "food_recognition_requested",
                self.user_id,
                {
                    "user_id": self.user_id,
                    "request_id": self.request_id,
                },
            ),
            (
                "food_recognition_confirmed",
                self.user_id,
                {
                    "user_id": self.user_id,
                    "request_id": self.request_id,
                },
            ),
            (
                "food_recognition_rejected",
                self.user_id,
                {
                    "user_id": self.user_id,
                    "request_id": self.request_id,
                },
            ),
            (
                "llm_recommendation_requested",
                self.user_id,
                {
                    "user_id": self.user_id,
                    "request_id": self.request_id,
                },
            ),
        ]

    def test_build_all_authorized_events(self):
        cases = self.event_cases()

        self.assertEqual(
            {event for event, _, _ in cases},
            ALLOWED_EVENTS,
        )

        self.assertEqual(len(ALLOWED_EVENTS), 12)

        for event, actor_id, data in cases:
            with self.subTest(event=event):
                document = build_activity_event(
                    event=event,
                    actor_id=actor_id,
                    data=data,
                )

                self.assertEqual(document["event"], event)

                self.assertEqual(
                    document["category"],
                    EVENT_CATEGORIES[event],
                )

                self.assertEqual(
                    document["service"],
                    "svc-business",
                )

                self.assertEqual(
                    document["actor_id"],
                    str(actor_id),
                )

                expected_data = {
                    field: (
                        str(value)
                        if isinstance(value, UUID)
                        else value
                    )
                    for field, value in data.items()
                }

                self.assertEqual(
                    document["data"],
                    expected_data,
                )

                self.assertEqual(document["metadata"], {})

    def test_document_contains_expected_fields(self):
        document = self.build_profile_updated_event()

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
        document = self.build_profile_updated_event()

        self.assertEqual(
            UUID(document["event_id"]).version,
            4,
        )

    def test_event_identifiers_are_unique(self):
        first = self.build_profile_updated_event()
        second = self.build_profile_updated_event()

        self.assertNotEqual(
            first["event_id"],
            second["event_id"],
        )

    def test_timestamp_uses_utc_milliseconds(self):
        document = self.build_profile_updated_event()

        pattern = (
            r"^\d{4}-\d{2}-\d{2}T"
            r"\d{2}:\d{2}:\d{2}\.\d{3}Z$"
        )

        self.assertIsNotNone(
            re.fullmatch(pattern, document["timestamp"])
        )

    def test_uuid_values_are_normalized(self):
        document = self.build_profile_updated_event(
            actor_id=str(self.user_id).upper(),
            data={
                "user_id": self.user_id,
                "profile_id": str(self.profile_id).upper(),
                "modified_fields": ["weight"],
            },
        )

        self.assertEqual(
            document["actor_id"],
            str(self.user_id),
        )

        self.assertEqual(
            document["data"]["profile_id"],
            str(self.profile_id),
        )

    def test_rejects_unauthorized_events(self):
        invalid_events = (
            "user_registered",
            "role_created",
            "consumption_deleted",
            "nutritional_profile_deleted",
            "nutritional_goal_created",
            None,
            [],
        )

        for event in invalid_events:
            with self.subTest(event=event):
                with self.assertRaises(ValueError):
                    self.build_profile_updated_event(
                        event=event
                    )

    def test_all_events_require_authenticated_actor(self):
        for event, _, data in self.event_cases():
            with self.subTest(event=event):
                with self.assertRaises(ValueError):
                    build_activity_event(
                        event=event,
                        actor_id=None,
                        data=data,
                    )

    def test_rejects_invalid_actor_uuid(self):
        with self.assertRaises(ValueError):
            self.build_profile_updated_event(
                actor_id="invalid-uuid"
            )

    def test_rejects_actor_user_mismatch(self):
        for event, _, data in self.event_cases():
            if "user_id" not in data:
                continue

            with self.subTest(event=event):
                with self.assertRaises(ValueError):
                    build_activity_event(
                        event=event,
                        actor_id=self.actor_id,
                        data=data,
                    )

    def test_rejects_invalid_data_identifiers(self):
        for event, actor_id, data in self.event_cases():
            for field in data:
                if not field.endswith("_id"):
                    continue

                with self.subTest(event=event, field=field):
                    invalid_data = deepcopy(data)
                    invalid_data[field] = "invalid-uuid"

                    with self.assertRaises(ValueError):
                        build_activity_event(
                            event=event,
                            actor_id=actor_id,
                            data=invalid_data,
                        )

    def test_rejects_non_object_data(self):
        for data in (None, [], "invalid", 123):
            with self.subTest(data=data):
                with self.assertRaises(ValueError):
                    self.build_profile_updated_event(
                        data=data
                    )

    def test_rejects_missing_required_fields(self):
        for event, actor_id, data in self.event_cases():
            for field in data:
                with self.subTest(event=event, field=field):
                    invalid_data = deepcopy(data)
                    invalid_data.pop(field)

                    with self.assertRaises(ValueError):
                        build_activity_event(
                            event=event,
                            actor_id=actor_id,
                            data=invalid_data,
                        )

    def test_rejects_additional_data_fields(self):
        for event, actor_id, data in self.event_cases():
            with self.subTest(event=event):
                invalid_data = {
                    **data,
                    "unexpected_field": "synthetic-value",
                }

                with self.assertRaises(ValueError):
                    build_activity_event(
                        event=event,
                        actor_id=actor_id,
                        data=invalid_data,
                    )

    def test_accepts_all_profile_modified_fields(self):
        document = self.build_profile_updated_event(
            data={
                "user_id": self.user_id,
                "profile_id": self.profile_id,
                "modified_fields": [
                    "weight",
                    "height",
                    "sex",
                    "activity_level",
                ],
            },
        )

        self.assertEqual(
            document["data"]["modified_fields"],
            [
                "activity_level",
                "height",
                "sex",
                "weight",
            ],
        )

    def test_rejects_removed_profile_fields(self):
        for field in (
            "date_of_birth",
            "user_id",
            "id",
            "created_at",
            "updated_at",
        ):
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    self.build_profile_updated_event(
                        data={
                            "user_id": self.user_id,
                            "profile_id": self.profile_id,
                            "modified_fields": [field],
                        }
                    )

    def test_accepts_all_food_modified_fields(self):
        fields = [
            "category_id",
            "name",
            "description",
            "serving_size",
            "serving_unit",
            "nutrients",
        ]

        document = build_activity_event(
            event="food_updated",
            actor_id=self.actor_id,
            data={
                "food_id": self.food_id,
                "modified_fields": fields,
            },
        )

        self.assertEqual(
            document["data"]["modified_fields"],
            sorted(fields),
        )

    def test_accepts_all_consumption_modified_fields(self):
        document = build_activity_event(
            event="consumption_updated",
            actor_id=self.user_id,
            data={
                "user_id": self.user_id,
                "consumption_id": self.consumption_id,
                "modified_fields": [
                    "notes",
                    "consumed_at",
                ],
            },
        )

        self.assertEqual(
            document["data"]["modified_fields"],
            ["consumed_at", "notes"],
        )

    def test_rejects_unauthorized_consumption_fields(self):
        for field in (
            "items",
            "consumption_items",
            "user_id",
            "food_id",
            "quantity",
        ):
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    build_activity_event(
                        event="consumption_updated",
                        actor_id=self.user_id,
                        data={
                            "user_id": self.user_id,
                            "consumption_id": self.consumption_id,
                            "modified_fields": [field],
                        },
                    )

    def test_rejects_invalid_modified_fields(self):
        invalid_values = (
            None,
            [],
            "weight",
            ["weight", "weight"],
            [123],
            ["password"],
            ["weight"] * 33,
        )

        for fields in invalid_values:
            with self.subTest(fields=fields):
                with self.assertRaises(ValueError):
                    self.build_profile_updated_event(
                        data={
                            "user_id": self.user_id,
                            "profile_id": self.profile_id,
                            "modified_fields": fields,
                        }
                    )

    def test_metadata_defaults_to_empty_object(self):
        document = self.build_profile_updated_event()

        self.assertEqual(document["metadata"], {})

    def test_accepts_authorized_metadata(self):
        correlation_id = uuid4()
        source_event_id = uuid4()

        document = self.build_profile_updated_event(
            metadata={
                "correlation_id": correlation_id,
                "source_event_id": source_event_id,
                "duration_ms": 250,
            },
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
        for field in (
            "authorization",
            "prompt",
            "response",
            "image",
            "password",
        ):
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    self.build_profile_updated_event(
                        metadata={
                            field: "synthetic-value",
                        }
                    )

    def test_rejects_non_object_metadata(self):
        for metadata in ([], "invalid", 123):
            with self.subTest(metadata=metadata):
                with self.assertRaises(ValueError):
                    self.build_profile_updated_event(
                        metadata=metadata
                    )

    def test_rejects_invalid_metadata_uuid(self):
        for field in ("correlation_id", "source_event_id"):
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    self.build_profile_updated_event(
                        metadata={field: "invalid-uuid"}
                    )

    def test_rejects_invalid_duration(self):
        for duration in (
            -1,
            True,
            False,
            1.5,
            "100",
            9007199254740992,
        ):
            with self.subTest(duration=duration):
                with self.assertRaises(ValueError):
                    self.build_profile_updated_event(
                        metadata={"duration_ms": duration}
                    )

    def test_accepts_duration_boundaries(self):
        for duration in (0, 9007199254740991):
            with self.subTest(duration=duration):
                document = self.build_profile_updated_event(
                    metadata={"duration_ms": duration}
                )

                self.assertEqual(
                    document["metadata"]["duration_ms"],
                    duration,
                )

    def test_does_not_modify_original_input(self):
        data = {
            "user_id": self.user_id,
            "profile_id": self.profile_id,
            "modified_fields": ["weight", "height"],
        }

        metadata = {
            "correlation_id": uuid4(),
            "duration_ms": 100,
        }

        original_data = deepcopy(data)
        original_metadata = deepcopy(metadata)

        self.build_profile_updated_event(
            data=data,
            metadata=metadata,
        )

        self.assertEqual(data, original_data)
        self.assertEqual(metadata, original_metadata)