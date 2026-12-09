from unittest.mock import patch
from uuid import uuid4

from django.test import SimpleTestCase, override_settings

from rest_framework import status
from rest_framework.test import APIClient

from documents.activity_serializers import ActivityQuerySerializer


@override_settings(
    ACTIVITY_QUERY_TOKEN="d" * 64,
    ACTIVITY_SERVICE_TOKENS={
        "svc-identity": "a" * 64,
        "svc-business": "b" * 64,
        "svc-ai": "c" * 64,
    },
)
class ActivityQueryTests(SimpleTestCase):
    """Test activity history query operations."""

    def setUp(self):
        self.client = APIClient()
        self.url = "/api/documents/activity-events/"

        self.client.credentials(
            HTTP_AUTHORIZATION="Bearer " + ("d" * 64)
        )

    def test_default_query_parameters(self):
        serializer = ActivityQuerySerializer(data={})

        self.assertTrue(serializer.is_valid())
        self.assertEqual(
            serializer.validated_data,
            {
                "limit": 20,
                "offset": 0,
            },
        )

    def test_valid_query_filters(self):
        user_id = uuid4()

        serializer = ActivityQuerySerializer(data={
            "user_id": str(user_id),
            "event": "login_succeeded",
            "service": "svc-identity",
            "start_date": "2026-12-01T00:00:00Z",
            "end_date": "2026-12-06T23:59:59Z",
            "limit": 10,
            "offset": 5,
        })

        self.assertTrue(
            serializer.is_valid(),
            serializer.errors,
        )

        self.assertEqual(
            serializer.validated_data["user_id"],
            user_id,
        )

    def test_invalid_query_parameters(self):
        invalid_parameters = (
            {"user_id": "invalid"},
            {"event": "$where"},
            {"service": "unknown"},
            {"limit": 0},
            {"limit": 101},
            {"offset": -1},
            {"offset": 10001},
            {"start_date": "invalid"},
            {"unexpected_field": "value"},
            {
                "start_date": "2026-12-06T00:00:00Z",
                "end_date": "2026-12-01T00:00:00Z",
            },
        )

        for parameters in invalid_parameters:
            with self.subTest(parameters=parameters):
                serializer = ActivityQuerySerializer(
                    data=parameters
                )

                self.assertFalse(serializer.is_valid())

    @patch("documents.activity_views.list_activity_events")
    def test_authorized_query(self, repository):
        repository.return_value = []

        response = self.client.get(
            self.url,
            {"limit": 10, "offset": 5},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["code"],
            "activity_events_retrieved",
        )

        self.assertEqual(
            response.data["data"],
            {
                "count": 0,
                "limit": 10,
                "offset": 5,
                "results": [],
            },
        )

        repository.assert_called_once_with(
            limit=10,
            offset=5,
        )

    @patch("documents.activity_views.list_activity_events")
    def test_invalid_query_is_rejected(self, repository):
        response = self.client.get(
            self.url,
            {"limit": 101},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertEqual(
            response.data["code"],
            "invalid_activity_query",
        )

        repository.assert_not_called()

    @patch("documents.activity_views.list_activity_events")
    def test_producers_cannot_query_history(self, repository):
        for token in ("a" * 64, "b" * 64, "c" * 64):
            self.client.credentials(
                HTTP_AUTHORIZATION=f"Bearer {token}"
            )

            response = self.client.get(self.url)

            self.assertEqual(
                response.status_code,
                status.HTTP_403_FORBIDDEN,
            )

        repository.assert_not_called()

    @patch("documents.activity_views.list_activity_events")
    def test_unauthenticated_query(self, repository):
        self.client.credentials()

        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        repository.assert_not_called()

    @patch("documents.activity_views.store_activity_event")
    def test_query_token_cannot_create_events(self, repository):
        response = self.client.post(
            self.url,
            {},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        repository.assert_not_called()