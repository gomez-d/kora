from unittest.mock import patch
from uuid import uuid4

from bson import ObjectId

from django.test import SimpleTestCase, override_settings

from rest_framework import status
from rest_framework.test import APIClient


TEST_ACTIVITY_SERVICE_TOKENS = {
    "svc-identity": "a" * 64,
    "svc-business": "b" * 64,
    "svc-ai": "c" * 64,
}


@override_settings(
    ACTIVITY_SERVICE_TOKENS=TEST_ACTIVITY_SERVICE_TOKENS
)
class ActivityAuthenticationTests(SimpleTestCase):
    """Test activity event authentication and source authorization."""

    def setUp(self):
        self.client = APIClient()
        self.url = "/api/documents/activity-events/"
        self.object_id = str(ObjectId())

        self.document = {
            "event_id": str(uuid4()),
            "event": "user_registered",
            "category": "user_activity",
            "service": "svc-identity",
            "timestamp": "2026-12-03T12:00:00.000Z",
            "actor_id": None,
            "data": {
                "user_id": str(uuid4()),
            },
            "metadata": {},
        }

        # Mock persistence to prevent real MongoDB operations.
        self.repository_patcher = patch(
            "documents.activity_views.store_activity_event"
        )

        self.repository = self.repository_patcher.start()

        self.addCleanup(
            self.repository_patcher.stop
        )

        self.repository.return_value = {
            "created": True,
            "document": {
                **self.document,
                "_id": self.object_id,
            },
        }

    def authenticate_service(self, service_name):
        token = TEST_ACTIVITY_SERVICE_TOKENS[service_name]

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {token}"
        )

    def test_missing_credentials(self):
        response = self.client.post(
            self.url,
            self.document,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        self.assertEqual(
            response.data["code"],
            "invalid_service_credentials",
        )

        self.repository.assert_not_called()

    def test_invalid_token(self):
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {'d' * 64}"
        )

        response = self.client.post(
            self.url,
            self.document,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        self.assertEqual(
            response.data["code"],
            "invalid_service_credentials",
        )

        self.repository.assert_not_called()

    def test_invalid_authentication_scheme(self):
        token = TEST_ACTIVITY_SERVICE_TOKENS["svc-identity"]

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Basic {token}"
        )

        response = self.client.post(
            self.url,
            self.document,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        self.repository.assert_not_called()

    def test_malformed_authorization_header(self):
        self.client.credentials(
            HTTP_AUTHORIZATION="Bearer"
        )

        response = self.client.post(
            self.url,
            self.document,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        self.repository.assert_not_called()

    def test_authentication_header_is_returned(self):
        response = self.client.post(
            self.url,
            self.document,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        self.assertEqual(
            response["WWW-Authenticate"],
            "Bearer",
        )

        self.repository.assert_not_called()

    def test_valid_service_credentials(self):
        self.authenticate_service("svc-identity")

        response = self.client.post(
            self.url,
            self.document,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        self.assertTrue(response.data["success"])

        self.assertEqual(
            response.data["code"],
            "activity_event_created",
        )

        self.assertEqual(
            response.data["data"]["id"],
            self.object_id,
        )

        self.assertEqual(
            response.data["data"]["event_id"],
            self.document["event_id"],
        )

        self.repository.assert_called_once_with(
            self.document
        )

    def test_unauthorized_business_source(self):
        self.authenticate_service("svc-business")

        response = self.client.post(
            self.url,
            self.document,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.assertEqual(
            response.data["code"],
            "unauthorized_event_source",
        )

        self.repository.assert_not_called()

    def test_unauthorized_ai_source(self):
        self.authenticate_service("svc-ai")

        response = self.client.post(
            self.url,
            self.document,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.assertEqual(
            response.data["code"],
            "unauthorized_event_source",
        )

        self.repository.assert_not_called()