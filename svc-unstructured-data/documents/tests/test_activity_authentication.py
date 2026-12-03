from uuid import uuid4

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

    def test_authentication_header_is_returned(self):
        response = self.client.post(
            self.url,
            self.document,
            format="json",
        )

        self.assertEqual(
            response["WWW-Authenticate"],
            "Bearer",
        )

    def test_valid_service_credentials(self):
        self.authenticate_service("svc-identity")

        response = self.client.post(
            self.url,
            self.document,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_503_SERVICE_UNAVAILABLE,
        )

        self.assertEqual(
            response.data["code"],
            "activity_storage_unavailable",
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