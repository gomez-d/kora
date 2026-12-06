"""Integration tests for Identity RBAC activity events."""

from datetime import date
from unittest.mock import patch
from uuid import uuid4

from django.test import TestCase

from rest_framework import status
from rest_framework.test import APIRequestFactory, force_authenticate

from activity.event_catalog import (
    ROLE_CREATED,
    ROLE_UPDATED,
    ROLE_DELETED,
    PERMISSION_CREATED,
    PERMISSION_UPDATED,
    PERMISSION_DELETED,
    USER_ROLE_ASSIGNED,
    USER_ROLE_REMOVED,
    ROLE_PERMISSION_ASSIGNED,
    ROLE_PERMISSION_REMOVED,
)

from users.models import User

from rbac.models import (
    Role,
    Permission,
    UserRole,
    RolePermission,
)

from rbac.views import (
    RoleView,
    RoleDetailView,
    PermissionView,
    PermissionDetailView,
    UserRoleView,
    UserRoleDetailView,
    RolePermissionView,
    RolePermissionDetailView,
)


class RBACActivityIntegrationTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.admin_role, _ = Role.objects.get_or_create(
            name="ACTIVITY_TEST_ADMIN"
        )

        cls.target_role = Role.objects.create(
            name="ACTIVITY_TEST_ROLE",
            description="Original role description",
        )

        cls.target_permission = Permission.objects.create(
            name="activity_test.read",
            resource="activity_test",
            action="read",
            description="Original permission description",
        )

        cls.admin = User.objects.create_user(
            email="rbac-activity-admin@example.com",
            password="Synthetic-Test!4829",
            first_name="Test",
            last_name="Admin",
            date_of_birth=date(1995, 1, 1),
        )

        cls.user = User.objects.create_user(
            email="rbac-activity-user@example.com",
            password="Synthetic-Test!4829",
            first_name="Test",
            last_name="User",
            date_of_birth=date(2000, 1, 1),
        )

        UserRole.objects.create(
            user=cls.admin,
            role=cls.admin_role,
        )

        required_permissions = (
            "roles.read",
            "roles.create",
            "roles.update",
            "roles.delete",
            "permissions.read",
            "permissions.create",
            "permissions.update",
            "permissions.delete",
            "user_roles.read_any",
            "user_roles.assign",
            "user_roles.remove",
            "role_permissions.read",
            "role_permissions.assign",
            "role_permissions.remove",
        )

        for name in required_permissions:
            resource, action = name.split(".", 1)

            permission, _ = Permission.objects.get_or_create(
                name=name,
                defaults={
                    "resource": resource,
                    "action": action,
                },
            )

            RolePermission.objects.get_or_create(
                role=cls.admin_role,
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

        audit_patcher = patch(
            "rbac.views.send_identity_event"
        )

        audit_patcher.start()
        self.addCleanup(audit_patcher.stop)

    def execute_request(
        self,
        view,
        method,
        data=None,
        actor=None,
        authenticated=True,
        **kwargs,
    ):
        """Execute a view and its registered commit callbacks."""

        request_method = getattr(self.factory, method)

        request = request_method(
            "/",
            data=data or {},
            format="json",
        )

        if authenticated:
            force_authenticate(
                request,
                user=actor if actor is not None else self.admin,
            )

        with self.captureOnCommitCallbacks(execute=True):
            response = view.as_view()(
                request,
                **kwargs,
            )

        return response

    def assert_activity_event(self, event, data):
        """Verify the generated RBAC activity document."""

        self.mock_send.assert_called_once()

        document = self.mock_send.call_args.args[0]

        self.assertEqual(document["event"], event)
        self.assertEqual(document["service"], "svc-identity")
        self.assertEqual(
            document["category"],
            "rbac_administration",
        )
        self.assertEqual(
            document["actor_id"],
            str(self.admin.id),
        )
        self.assertEqual(document["data"], data)
        self.assertEqual(document["metadata"], {})

        self.assertIn("event_id", document)
        self.assertIn("timestamp", document)

    # Role administration

    def test_role_creation_records_activity(self):
        response = self.execute_request(
            RoleView,
            "post",
            data={
                "name": "NEW_ACTIVITY_ROLE",
                "description": "Activity integration test",
            },
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        role = Role.objects.get(
            name="NEW_ACTIVITY_ROLE"
        )

        self.assert_activity_event(
            ROLE_CREATED,
            {"role_id": str(role.id)},
        )

    def test_duplicate_role_does_not_record_activity(self):
        response = self.execute_request(
            RoleView,
            "post",
            data={"name": self.target_role.name},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.mock_send.assert_not_called()

    def test_role_update_records_activity(self):
        response = self.execute_request(
            RoleDetailView,
            "patch",
            role_id=self.target_role.id,
            data={
                "name": "UPDATED_ACTIVITY_ROLE",
                "description": "Updated description",
            },
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.target_role.refresh_from_db()

        self.assertEqual(
            self.target_role.name,
            "UPDATED_ACTIVITY_ROLE",
        )

        self.assert_activity_event(
            ROLE_UPDATED,
            {
                "role_id": str(self.target_role.id),
                "modified_fields": [
                    "description",
                    "name",
                ],
            },
        )

    def test_unchanged_role_does_not_record_activity(self):
        response = self.execute_request(
            RoleDetailView,
            "patch",
            role_id=self.target_role.id,
            data={
                "name": self.target_role.name,
                "description": self.target_role.description,
            },
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.mock_send.assert_not_called()

    def test_role_deletion_records_activity(self):
        role_id = self.target_role.id

        response = self.execute_request(
            RoleDetailView,
            "delete",
            role_id=role_id,
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertFalse(
            Role.objects.filter(id=role_id).exists()
        )

        self.assert_activity_event(
            ROLE_DELETED,
            {"role_id": str(role_id)},
        )

    def test_missing_role_does_not_record_activity(self):
        response = self.execute_request(
            RoleDetailView,
            "delete",
            role_id=uuid4(),
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        self.mock_send.assert_not_called()

    # Permission administration

    def test_permission_creation_records_activity(self):
        response = self.execute_request(
            PermissionView,
            "post",
            data={
                "name": "activity_test.create",
                "resource": "activity_test",
                "action": "create",
                "description": "Activity test permission",
            },
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        permission = Permission.objects.get(
            name="activity_test.create"
        )

        self.assert_activity_event(
            PERMISSION_CREATED,
            {"permission_id": str(permission.id)},
        )

    def test_duplicate_permission_does_not_record_activity(self):
        response = self.execute_request(
            PermissionView,
            "post",
            data={
                "name": self.target_permission.name,
                "resource": self.target_permission.resource,
                "action": self.target_permission.action,
            },
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.mock_send.assert_not_called()

    def test_permission_update_records_activity(self):
        response = self.execute_request(
            PermissionDetailView,
            "patch",
            permission_id=self.target_permission.id,
            data={
                "name": "activity_test.update",
                "action": "update",
                "description": "Updated description",
            },
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.target_permission.refresh_from_db()

        self.assertEqual(
            self.target_permission.action,
            "update",
        )

        self.assert_activity_event(
            PERMISSION_UPDATED,
            {
                "permission_id": str(
                    self.target_permission.id
                ),
                "modified_fields": [
                    "action",
                    "description",
                    "name",
                ],
            },
        )

    def test_unchanged_permission_does_not_record_activity(self):
        response = self.execute_request(
            PermissionDetailView,
            "patch",
            permission_id=self.target_permission.id,
            data={
                "name": self.target_permission.name,
                "action": self.target_permission.action,
                "resource": self.target_permission.resource,
                "description": self.target_permission.description,
            },
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.mock_send.assert_not_called()

    def test_invalid_permission_update_does_not_record_activity(self):
        response = self.execute_request(
            PermissionDetailView,
            "patch",
            permission_id=self.target_permission.id,
            data={"name": ""},
        )

        # Verify validation failure independently of HTTP status.
        self.assertFalse(response.data["success"])

        self.mock_send.assert_not_called()

    def test_permission_deletion_records_activity(self):
        permission_id = self.target_permission.id

        response = self.execute_request(
            PermissionDetailView,
            "delete",
            permission_id=permission_id,
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertFalse(
            Permission.objects.filter(
                id=permission_id
            ).exists()
        )

        self.assert_activity_event(
            PERMISSION_DELETED,
            {"permission_id": str(permission_id)},
        )

    def test_missing_permission_does_not_record_activity(self):
        response = self.execute_request(
            PermissionDetailView,
            "delete",
            permission_id=uuid4(),
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        self.mock_send.assert_not_called()

    # User-role administration

    def test_user_role_assignment_records_activity(self):
        response = self.execute_request(
            UserRoleView,
            "post",
            data={
                "user": str(self.user.id),
                "role": str(self.target_role.id),
            },
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        self.assertTrue(
            UserRole.objects.filter(
                user=self.user,
                role=self.target_role,
            ).exists()
        )

        self.assert_activity_event(
            USER_ROLE_ASSIGNED,
            {
                "user_id": str(self.user.id),
                "role_id": str(self.target_role.id),
            },
        )

    def test_duplicate_user_role_does_not_record_activity(self):
        UserRole.objects.create(
            user=self.user,
            role=self.target_role,
        )

        response = self.execute_request(
            UserRoleView,
            "post",
            data={
                "user": str(self.user.id),
                "role": str(self.target_role.id),
            },
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.mock_send.assert_not_called()

    def test_user_role_removal_records_activity(self):
        association = UserRole.objects.create(
            user=self.user,
            role=self.target_role,
        )

        association_id = association.id

        response = self.execute_request(
            UserRoleDetailView,
            "delete",
            user_role_id=association_id,
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertFalse(
            UserRole.objects.filter(
                id=association_id
            ).exists()
        )

        self.assertTrue(
            User.objects.filter(id=self.user.id).exists()
        )

        self.assertTrue(
            Role.objects.filter(id=self.target_role.id).exists()
        )

        self.assert_activity_event(
            USER_ROLE_REMOVED,
            {
                "user_id": str(self.user.id),
                "role_id": str(self.target_role.id),
            },
        )

    def test_missing_user_role_does_not_record_activity(self):
        response = self.execute_request(
            UserRoleDetailView,
            "delete",
            user_role_id=uuid4(),
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        self.mock_send.assert_not_called()

    # Role-permission administration

    def test_role_permission_assignment_records_activity(self):
        response = self.execute_request(
            RolePermissionView,
            "post",
            data={
                "role": str(self.target_role.id),
                "permission": str(self.target_permission.id),
            },
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        self.assertTrue(
            RolePermission.objects.filter(
                role=self.target_role,
                permission=self.target_permission,
            ).exists()
        )

        self.assert_activity_event(
            ROLE_PERMISSION_ASSIGNED,
            {
                "role_id": str(self.target_role.id),
                "permission_id": str(
                    self.target_permission.id
                ),
            },
        )

    def test_duplicate_role_permission_does_not_record_activity(self):
        RolePermission.objects.create(
            role=self.target_role,
            permission=self.target_permission,
        )

        response = self.execute_request(
            RolePermissionView,
            "post",
            data={
                "role": str(self.target_role.id),
                "permission": str(self.target_permission.id),
            },
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.mock_send.assert_not_called()

    def test_role_permission_removal_records_activity(self):
        association = RolePermission.objects.create(
            role=self.target_role,
            permission=self.target_permission,
        )

        association_id = association.id

        response = self.execute_request(
            RolePermissionDetailView,
            "delete",
            role_permission_id=association_id,
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertFalse(
            RolePermission.objects.filter(
                id=association_id
            ).exists()
        )

        self.assertTrue(
            Role.objects.filter(id=self.target_role.id).exists()
        )

        self.assertTrue(
            Permission.objects.filter(
                id=self.target_permission.id
            ).exists()
        )

        self.assert_activity_event(
            ROLE_PERMISSION_REMOVED,
            {
                "role_id": str(self.target_role.id),
                "permission_id": str(
                    self.target_permission.id
                ),
            },
        )

    def test_missing_role_permission_does_not_record_activity(self):
        response = self.execute_request(
            RolePermissionDetailView,
            "delete",
            role_permission_id=uuid4(),
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        self.mock_send.assert_not_called()

    # Authorization and read operations

    def test_unauthenticated_request_does_not_record_activity(self):
        response = self.execute_request(
            RoleView,
            "post",
            authenticated=False,
            data={"name": "UNAUTHORIZED_ROLE"},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        self.mock_send.assert_not_called()

    def test_unauthorized_request_does_not_record_activity(self):
        response = self.execute_request(
            RoleView,
            "post",
            actor=self.user,
            data={"name": "UNAUTHORIZED_ROLE"},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.mock_send.assert_not_called()

    def test_read_operations_do_not_record_activity(self):
        views = (
            RoleView,
            PermissionView,
            UserRoleView,
            RolePermissionView,
        )

        for view in views:
            with self.subTest(view=view.__name__):
                response = self.execute_request(
                    view,
                    "get",
                )

                self.assertEqual(
                    response.status_code,
                    status.HTTP_200_OK,
                )

        self.mock_send.assert_not_called()

    # Cascading deletions

    def test_role_cascade_does_not_record_additional_events(self):
        role_id = self.target_role.id

        UserRole.objects.create(
            user=self.user,
            role=self.target_role,
        )

        RolePermission.objects.create(
            role=self.target_role,
            permission=self.target_permission,
        )

        response = self.execute_request(
            RoleDetailView,
            "delete",
            role_id=role_id,
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertFalse(
            UserRole.objects.filter(role_id=role_id).exists()
        )

        self.assertFalse(
            RolePermission.objects.filter(
                role_id=role_id
            ).exists()
        )

        self.assert_activity_event(
            ROLE_DELETED,
            {"role_id": str(role_id)},
        )

    def test_permission_cascade_does_not_record_additional_events(self):
        permission_id = self.target_permission.id

        RolePermission.objects.create(
            role=self.target_role,
            permission=self.target_permission,
        )

        response = self.execute_request(
            PermissionDetailView,
            "delete",
            permission_id=permission_id,
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertFalse(
            RolePermission.objects.filter(
                permission_id=permission_id
            ).exists()
        )

        self.assert_activity_event(
            PERMISSION_DELETED,
            {"permission_id": str(permission_id)},
        )

    # Best-effort delivery

    def test_role_creation_survives_delivery_failure(self):
        self.mock_send.return_value = {
            "success": False,
            "error": "service_unavailable",
        }

        response = self.execute_request(
            RoleView,
            "post",
            data={"name": "DELIVERY_FAILURE_ROLE"},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        self.assertTrue(
            Role.objects.filter(
                name="DELIVERY_FAILURE_ROLE"
            ).exists()
        )

        self.mock_send.assert_called_once()

    def test_permission_deletion_survives_delivery_failure(self):
        permission_id = self.target_permission.id

        self.mock_send.side_effect = RuntimeError(
            "Synthetic delivery failure"
        )

        response = self.execute_request(
            PermissionDetailView,
            "delete",
            permission_id=permission_id,
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertFalse(
            Permission.objects.filter(
                id=permission_id
            ).exists()
        )

        self.mock_send.assert_called_once()