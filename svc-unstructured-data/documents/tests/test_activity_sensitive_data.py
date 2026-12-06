from django.test import SimpleTestCase

from documents.activity_schema_validator import (
    InvalidActivityEventError,
)
from documents.activity_sensitive_data_validator import (
    validate_sensitive_data,
)


class ActivitySensitiveDataTests(SimpleTestCase):

    def test_reject_sensitive_fields(self):
        sensitive_fields = (
            "password",
            "password_hash",
            "access_token",
            "refresh_token",
            "jwt",
            "authorization",
            "api_key",
            "client_secret",
            "private_key",
            "credentials",
            "database_url",
            "email",
            "first_name",
            "last_name",
            "date_of_birth",
            "phone_number",
            "address",
            "prompt",
        )

        for field in sensitive_fields:
            with self.subTest(field=field):
                with self.assertRaises(InvalidActivityEventError):
                    validate_sensitive_data({
                        "data": {
                            field: "test_value",
                        },
                    })

    def test_reject_normalized_sensitive_fields(self):
        for field in ("PASSWORD", "Api-Key", "Access-Token"):
            with self.subTest(field=field):
                with self.assertRaises(InvalidActivityEventError):
                    validate_sensitive_data({
                        "data": {
                            field: "test_value",
                        },
                    })

    def test_reject_sensitive_values(self):
        sensitive_values = (
            "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.signature",
            "Bearer test_token",
            "sk-12345678901234567890",
            "-----BEGIN PRIVATE KEY-----",
            "postgresql://user:password@localhost/database",
            "user@example.com",
            "pbkdf2_sha256$1000$salt$hash",
        )

        for value in sensitive_values:
            with self.assertRaises(InvalidActivityEventError):
                validate_sensitive_data({
                    "data": {
                        "value": value,
                    },
                })

    def test_reject_nested_sensitive_information(self):
        document = {
            "metadata": {
                "context": [
                    {
                        "password": "test_password",
                    },
                ],
            },
        }

        with self.assertRaises(InvalidActivityEventError):
            validate_sensitive_data(document)

    def test_allow_modified_field_names(self):
        document = {
            "data": {
                "modified_fields": [
                    "email",
                    "first_name",
                    "last_name",
                    "date_of_birth",
                ],
            },
        }

        self.assertEqual(
            validate_sensitive_data(document),
            document,
        )

    def test_allow_non_sensitive_information(self):
        document = {
            "event": "user_updated",
            "service": "svc-identity",
            "actor_id": "550e8400-e29b-41d4-a716-446655440000",
            "data": {
                "user_id": "550e8400-e29b-41d4-a716-446655440000",
                "modified_fields": ["email"],
            },
            "metadata": {
                "duration_ms": 100,
            },
        }

        self.assertEqual(
            validate_sensitive_data(document),
            document,
        )

    def test_error_does_not_expose_sensitive_information(self):
        secret = "test_private_password"

        with self.assertRaises(InvalidActivityEventError) as context:
            validate_sensitive_data({
                "data": {
                    "password": secret,
                },
            })

        self.assertNotIn(secret, str(context.exception))