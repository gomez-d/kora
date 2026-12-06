"""Integration tests for Identity user activity events."""

from datetime import date
from unittest.mock import patch
from uuid import uuid4

from django.test import TestCase

from rest_framework import status
from rest_framework.test import APIRequestFactory, force_authenticate

from activity.event_catalog import (
    USER_REGISTERED,
    LOGIN_SUCCEEDED,
    USER_UPDATED,
    USER_DEACTIVATED,
)

from users.models import User
from users.views import (
    UserRegistrationView,
    UserLoginView,
    UserUpdateView,
    UserDetailView,
)

from rbac.models import (
    Role,
    Permission,
    UserRole,
    RolePermission,
)


class UserActivityIntegrationTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.default_role, _ = Role.objects.get_or_create(
            name="USER"
        )

        cls.admin_role, _ = Role.objects.get_or_create(
            name="ACTIVITY_TEST_ADMIN"
        )

        cls.password = "Synthetic-Test!4829"

        cls.user = User.objects.create_user(
            email="activity-user@example.com",
            password=cls.password,
            first_name="Test",
            last_name="User",
            date_of_birth=date(2000, 1, 1),
        )

        cls.admin = User.objects.create_user(
            email="activity-admin@example.com",
            password=cls.password,
            first_name="Test",
            last_name="Admin",
            date_of_birth=date(1995, 1, 1),
        )

        UserRole.objects.create(
            user=cls.user,
            role=cls.default_role,
        )

        UserRole.objects.create(
            user=cls.admin,
            role=cls.admin_role,
        )

        cls.assign_permission(
            cls.default_role,
            "users.update_self",
        )

        cls.assign_permission(
            cls.default_role,
            "users.deactivate_self",
        )

        cls.assign_permission(
            cls.admin_role,
            "users.deactivate_any",
        )

    @classmethod
    def assign_permission(cls, role, name):
        """Assign the permission required by a tested operation."""

        resource, action = name.split(".", 1)

        permission, _ = Permission.objects.get_or_create(
            name=name,
            defaults={
                "resource": resource,
                "action": action,
            },
        )

        RolePermission.objects.get_or_create(
            role=role,
            permission=permission,
        )

    def setUp(self):
        self.factory = APIRequestFactory()

        activity_patcher = patch(
            "activity.event_service.send_activity_event"
        )

        self.mock_send = activity_patcher.start()
        self.addCleanup(activity_patcher.stop)

        self.mock_send.return_value = {
            "success": True,
            "code": "activity_event_created",
            "status_code": 201,
        }

        # Prevent communication through the existing audit mechanism.
        for target in (
            "users.serializers.send_identity_event",
            "users.views.send_identity_event",
        ):
            patcher = patch(target)
            patcher.start()
            self.addCleanup(patcher.stop)

    def execute_request(
        self,
        view,
        method,
        data=None,
        actor=None,
        **kwargs,
    ):
        """Execute a view and its registered commit callbacks."""

        request_method = getattr(self.factory, method)

        request = request_method(
            "/",
            data=data or {},
            format="json",
        )

        if actor is not None:
            force_authenticate(request, user=actor)

        with self.captureOnCommitCallbacks(execute=True):
            response = view.as_view()(
                request,
                **kwargs,
            )

        return response

    def registration_data(self):
        """Return valid registration data."""

        return {
            "email": "new-activity-user@example.com",
            "password": self.password,
            "first_name": "New",
            "last_name": "User",
            "date_of_birth": "2001-01-01",
        }

    def assert_activity_event(self, event, actor_id, data):
        """Verify the generated activity document."""

        self.mock_send.assert_called_once()

        document = self.mock_send.call_args.args[0]

        self.assertEqual(document["event"], event)
        self.assertEqual(document["service"], "svc-identity")
        self.assertEqual(document["category"], "user_activity")

        self.assertEqual(
            document["actor_id"],
            str(actor_id) if actor_id is not None else None,
        )

        self.assertEqual(document["data"], data)

        self.assertEqual(document["metadata"], {})

        self.assertIn("event_id", document)
        self.assertIn("timestamp", document)

    # User registration

    def test_successful_registration_records_activity(self):
        response = self.execute_request(
            UserRegistrationView,
            "post",
            data=self.registration_data(),
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        user = User.objects.get(
            email="new-activity-user@example.com"
        )

        self.assertTrue(
            UserRole.objects.filter(
                user=user,
                role=self.default_role,
            ).exists()
        )

        self.assert_activity_event(
            USER_REGISTERED,
            None,
            {"user_id": str(user.id)},
        )

    def test_invalid_registration_does_not_record_activity(self):
        data = self.registration_data()
        data.pop("email")

        response = self.execute_request(
            UserRegistrationView,
            "post",
            data=data,
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.mock_send.assert_not_called()

    def test_duplicate_registration_does_not_record_activity(self):
        data = self.registration_data()
        data["email"] = self.user.email

        response = self.execute_request(
            UserRegistrationView,
            "post",
            data=data,
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.mock_send.assert_not_called()

    def test_registration_survives_delivery_failure(self):
        self.mock_send.return_value = {
            "success": False,
            "error": "service_unavailable",
        }

        response = self.execute_request(
            UserRegistrationView,
            "post",
            data=self.registration_data(),
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        self.assertTrue(
            User.objects.filter(
                email="new-activity-user@example.com"
            ).exists()
        )

        self.mock_send.assert_called_once()

    # User login

    def test_successful_login_records_activity(self):
        response = self.execute_request(
            UserLoginView,
            "post",
            data={
                "email": self.user.email,
                "password": self.password,
            },
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertTrue(response.data["data"]["access"])
        self.assertTrue(response.data["data"]["refresh"])

        self.assert_activity_event(
            LOGIN_SUCCEEDED,
            self.user.id,
            {"user_id": str(self.user.id)},
        )

    def test_invalid_credentials_do_not_record_activity(self):
        response = self.execute_request(
            UserLoginView,
            "post",
            data={
                "email": self.user.email,
                "password": "incorrect-password",
            },
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        self.mock_send.assert_not_called()

    def test_invalid_login_data_does_not_record_activity(self):
        response = self.execute_request(
            UserLoginView,
            "post",
            data={"email": self.user.email},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.mock_send.assert_not_called()

    def test_login_survives_delivery_failure(self):
        self.mock_send.return_value = {
            "success": False,
            "error": "timeout",
        }

        response = self.execute_request(
            UserLoginView,
            "post",
            data={
                "email": self.user.email,
                "password": self.password,
            },
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertTrue(response.data["data"]["access"])
        self.assertTrue(response.data["data"]["refresh"])

        self.mock_send.assert_called_once()

    # User update

    def test_effective_update_records_activity(self):
        response = self.execute_request(
            UserUpdateView,
            "patch",
            actor=self.user,
            user_id=self.user.id,
            data={"first_name": "Updated"},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.user.refresh_from_db()

        self.assertEqual(self.user.first_name, "Updated")

        self.assert_activity_event(
            USER_UPDATED,
            self.user.id,
            {
                "user_id": str(self.user.id),
                "modified_fields": ["first_name"],
            },
        )

    def test_multiple_field_updates_record_single_event(self):
        response = self.execute_request(
            UserUpdateView,
            "patch",
            actor=self.user,
            user_id=self.user.id,
            data={
                "first_name": "Updated",
                "last_name": "Account",
            },
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assert_activity_event(
            USER_UPDATED,
            self.user.id,
            {
                "user_id": str(self.user.id),
                "modified_fields": [
                    "first_name",
                    "last_name",
                ],
            },
        )

    def test_unchanged_values_do_not_record_activity(self):
        response = self.execute_request(
            UserUpdateView,
            "patch",
            actor=self.user,
            user_id=self.user.id,
            data={
                "first_name": self.user.first_name,
                "last_name": self.user.last_name,
            },
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.mock_send.assert_not_called()

    def test_normalized_email_does_not_record_activity(self):
        response = self.execute_request(
            UserUpdateView,
            "patch",
            actor=self.user,
            user_id=self.user.id,
            data={"email": self.user.email.upper()},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.mock_send.assert_not_called()

    def test_invalid_update_does_not_record_activity(self):
        response = self.execute_request(
            UserUpdateView,
            "patch",
            actor=self.user,
            user_id=self.user.id,
            data={"first_name": ""},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.mock_send.assert_not_called()

    def test_unauthorized_update_does_not_record_activity(self):
        response = self.execute_request(
            UserUpdateView,
            "patch",
            actor=self.user,
            user_id=self.admin.id,
            data={"first_name": "Unauthorized"},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.mock_send.assert_not_called()

    # User deactivation

    def test_self_deactivation_records_activity(self):
        response = self.execute_request(
            UserDetailView,
            "delete",
            actor=self.user,
            user_id=self.user.id,
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.user.refresh_from_db()

        self.assertFalse(self.user.is_active)

        self.assert_activity_event(
            USER_DEACTIVATED,
            self.user.id,
            {"user_id": str(self.user.id)},
        )

    def test_administrative_deactivation_records_activity(self):
        response = self.execute_request(
            UserDetailView,
            "delete",
            actor=self.admin,
            user_id=self.user.id,
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.user.refresh_from_db()

        self.assertFalse(self.user.is_active)

        self.assert_activity_event(
            USER_DEACTIVATED,
            self.admin.id,
            {"user_id": str(self.user.id)},
        )

    def test_repeated_deactivation_does_not_record_activity(self):
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])

        response = self.execute_request(
            UserDetailView,
            "delete",
            actor=self.admin,
            user_id=self.user.id,
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.mock_send.assert_not_called()

    def test_missing_user_does_not_record_activity(self):
        response = self.execute_request(
            UserDetailView,
            "delete",
            actor=self.admin,
            user_id=uuid4(),
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        self.mock_send.assert_not_called()

    def test_unauthorized_deactivation_does_not_record_activity(self):
        response = self.execute_request(
            UserDetailView,
            "delete",
            actor=self.user,
            user_id=self.admin.id,
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.mock_send.assert_not_called()