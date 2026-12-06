"""Unit tests for the Identity activity event builder."""

import re

from copy import deepcopy
from datetime import datetime
from unittest import TestCase
from uuid import UUID, uuid4

from activity.event_builder import build_activity_event
from activity.event_catalog import ALLOWED_EVENTS, EVENT_CATEGORIES


class ActivityEventBuilderTests(TestCase):

    def setUp(self):
        self.user_id = uuid4()
        self.actor_id = uuid4()
        self.role_id = uuid4()
        self.permission_id = uuid4()

    def build_user_updated_event(self, **overrides):
        """Build a valid user update event for testing."""

        arguments = {
            "event": "user_updated",
            "actor_id": self.user_id,
            "data": {
                "user_id": self.user_id,
                "modified_fields": ["first_name"],
            },
        }

        arguments.update(overrides)

        return build_activity_event(**arguments)

    def test_build_all_authorized_events(self):
        """Verify that all fourteen authorized events can be built."""

        cases = [
            (
                "user_registered",
                None,
                {"user_id": self.user_id},
            ),
            (
                "user_updated",
                self.user_id,
                {
                    "user_id": self.user_id,
                    "modified_fields": ["first_name"],
                },
            ),
            (
                "user_deactivated",
                self.actor_id,
                {"user_id": self.user_id},
            ),
            (
                "login_succeeded",
                self.user_id,
                {"user_id": self.user_id},
            ),
            (
                "role_created",
                self.actor_id,
                {"role_id": self.role_id},
            ),
            (
                "role_updated",
                self.actor_id,
                {
                    "role_id": self.role_id,
                    "modified_fields": ["name"],
                },
            ),
            (
                "role_deleted",
                self.actor_id,
                {"role_id": self.role_id},
            ),
            (
                "permission_created",
                self.actor_id,
                {"permission_id": self.permission_id},
            ),
            (
                "permission_updated",
                self.actor_id,
                {
                    "permission_id": self.permission_id,
                    "modified_fields": ["description"],
                },
            ),
            (
                "permission_deleted",
                self.actor_id,
                {"permission_id": self.permission_id},
            ),
            (
                "user_role_assigned",
                self.actor_id,
                {
                    "user_id": self.user_id,
                    "role_id": self.role_id,
                },
            ),
            (
                "user_role_removed",
                self.actor_id,
                {
                    "user_id": self.user_id,
                    "role_id": self.role_id,
                },
            ),
            (
                "role_permission_assigned",
                self.actor_id,
                {
                    "role_id": self.role_id,
                    "permission_id": self.permission_id,
                },
            ),
            (
                "role_permission_removed",
                self.actor_id,
                {
                    "role_id": self.role_id,
                    "permission_id": self.permission_id,
                },
            ),
        ]

        self.assertEqual(
            {event for event, _, _ in cases},
            ALLOWED_EVENTS,
        )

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
                    "svc-identity",
                )
                self.assertEqual(
                    document["actor_id"],
                    str(actor_id) if actor_id else None,
                )
                self.assertEqual(
                    set(document["data"]),
                    set(data),
                )
                self.assertEqual(document["metadata"], {})

                for field, value in data.items():
                    expected = (
                        str(value)
                        if isinstance(value, UUID)
                        else value
                    )

                    self.assertEqual(
                        document["data"][field],
                        expected,
                    )

    def test_document_contains_expected_fields(self):
        document = self.build_user_updated_event()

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
        document = self.build_user_updated_event()

        event_id = UUID(document["event_id"])

        self.assertEqual(event_id.version, 4)
        self.assertEqual(
            str(event_id),
            document["event_id"],
        )

    def test_event_identifiers_are_unique(self):
        first = self.build_user_updated_event()
        second = self.build_user_updated_event()

        self.assertNotEqual(
            first["event_id"],
            second["event_id"],
        )

    def test_timestamp_uses_utc_milliseconds(self):
        document = self.build_user_updated_event()

        pattern = (
            r"^\d{4}-\d{2}-\d{2}T"
            r"\d{2}:\d{2}:\d{2}\.\d{3}Z$"
        )

        self.assertIsNotNone(
            re.fullmatch(pattern, document["timestamp"])
        )

        timestamp = datetime.fromisoformat(
            document["timestamp"].replace("Z", "+00:00")
        )

        self.assertEqual(
            timestamp.utcoffset().total_seconds(),
            0,
        )

    def test_uuid_values_are_normalized(self):
        document = self.build_user_updated_event(
            actor_id=str(self.user_id).upper(),
            data={
                "user_id": self.user_id,
                "modified_fields": ["first_name"],
            },
        )

        self.assertEqual(
            document["actor_id"],
            str(self.user_id),
        )
        self.assertEqual(
            document["data"]["user_id"],
            str(self.user_id),
        )

    def test_rejects_unauthorized_event(self):
        for event in (
            "logout_succeeded",
            "password_changed",
            "food_created",
            None,
            [],
        ):
            with self.subTest(event=event):
                with self.assertRaises(ValueError):
                    self.build_user_updated_event(event=event)

    def test_registration_requires_null_actor(self):
        with self.assertRaises(ValueError):
            build_activity_event(
                event="user_registered",
                actor_id=self.user_id,
                data={"user_id": self.user_id},
            )

    def test_authenticated_event_requires_actor(self):
        with self.assertRaises(ValueError):
            self.build_user_updated_event(actor_id=None)

    def test_rejects_invalid_actor_uuid(self):
        with self.assertRaises(ValueError):
            self.build_user_updated_event(
                actor_id="invalid-uuid"
            )

    def test_rejects_actor_user_mismatch(self):
        for event in ("user_updated", "login_succeeded"):
            data = {"user_id": self.user_id}

            if event == "user_updated":
                data["modified_fields"] = ["first_name"]

            with self.subTest(event=event):
                with self.assertRaises(ValueError):
                    build_activity_event(
                        event=event,
                        actor_id=self.actor_id,
                        data=data,
                    )

    def test_rejects_invalid_data_uuid(self):
        with self.assertRaises(ValueError):
            self.build_user_updated_event(
                data={
                    "user_id": "invalid-uuid",
                    "modified_fields": ["first_name"],
                },
            )

    def test_rejects_non_object_data(self):
        for data in (None, [], "invalid"):
            with self.subTest(data=data):
                with self.assertRaises(ValueError):
                    self.build_user_updated_event(data=data)

    def test_rejects_missing_data_fields(self):
        with self.assertRaises(ValueError):
            self.build_user_updated_event(
                data={"user_id": self.user_id}
            )

    def test_rejects_unexpected_data_fields(self):
        with self.assertRaises(ValueError):
            self.build_user_updated_event(
                data={
                    "user_id": self.user_id,
                    "modified_fields": ["first_name"],
                    "password": "synthetic-test-value",
                },
            )

    def test_rejects_unauthorized_modified_fields(self):
        for field in (
            "password",
            "is_staff",
            "is_superuser",
            "is_active",
            "roles",
        ):
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    self.build_user_updated_event(
                        data={
                            "user_id": self.user_id,
                            "modified_fields": [field],
                        },
                    )

    def test_rejects_invalid_modified_fields(self):
        invalid_values = [
            None,
            [],
            "first_name",
            ["first_name", "first_name"],
            [123],
            ["first_name"] * 33,
        ]

        for fields in invalid_values:
            with self.subTest(fields=fields):
                with self.assertRaises(ValueError):
                    self.build_user_updated_event(
                        data={
                            "user_id": self.user_id,
                            "modified_fields": fields,
                        },
                    )

    def test_modified_fields_are_sorted(self):
        document = self.build_user_updated_event(
            data={
                "user_id": self.user_id,
                "modified_fields": [
                    "last_name",
                    "first_name",
                    "email",
                ],
            },
        )

        self.assertEqual(
            document["data"]["modified_fields"],
            ["email", "first_name", "last_name"],
        )

    def test_modified_fields_are_event_specific(self):
        cases = [
            ("role_updated", "role_id", self.role_id),
            (
                "permission_updated",
                "permission_id",
                self.permission_id,
            ),
        ]

        for event, identifier, value in cases:
            with self.subTest(event=event):
                with self.assertRaises(ValueError):
                    build_activity_event(
                        event=event,
                        actor_id=self.actor_id,
                        data={
                            identifier: value,
                            "modified_fields": ["email"],
                        },
                    )

    def test_metadata_defaults_to_empty_object(self):
        document = self.build_user_updated_event()

        self.assertEqual(document["metadata"], {})

    def test_accepts_authorized_metadata(self):
        correlation_id = uuid4()
        source_event_id = uuid4()

        document = self.build_user_updated_event(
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
        with self.assertRaises(ValueError):
            self.build_user_updated_event(
                metadata={
                    "authorization": "synthetic-test-value"
                },
            )

    def test_rejects_non_object_metadata(self):
        for metadata in ([], "invalid", 123):
            with self.subTest(metadata=metadata):
                with self.assertRaises(ValueError):
                    self.build_user_updated_event(
                        metadata=metadata
                    )

    def test_rejects_invalid_metadata_uuid(self):
        for field in ("correlation_id", "source_event_id"):
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    self.build_user_updated_event(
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
                    self.build_user_updated_event(
                        metadata={"duration_ms": duration}
                    )

    def test_accepts_duration_boundaries(self):
        for duration in (0, 9007199254740991):
            with self.subTest(duration=duration):
                document = self.build_user_updated_event(
                    metadata={"duration_ms": duration}
                )

                self.assertEqual(
                    document["metadata"]["duration_ms"],
                    duration,
                )

    def test_does_not_modify_original_input(self):
        data = {
            "user_id": self.user_id,
            "modified_fields": ["last_name", "first_name"],
        }

        metadata = {
            "correlation_id": uuid4(),
            "duration_ms": 100,
        }

        original_data = deepcopy(data)
        original_metadata = deepcopy(metadata)

        self.build_user_updated_event(
            data=data,
            metadata=metadata,
        )

        self.assertEqual(data, original_data)
        self.assertEqual(metadata, original_metadata)