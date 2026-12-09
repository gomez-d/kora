from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import status
from rest_framework.permissions import IsAuthenticated

from users.models import User

from django.db import transaction

from rest_framework.permissions import IsAuthenticated
from rbac.permissions import HasKoraPermission
from clients.unstructured_data_client import send_identity_event

from rbac.models import (
    Role,
    Permission,
    UserRole,
    RolePermission
)

from rbac.serializers import (
    RoleReadSerializer,
    RoleWriteSerializer,
    PermissionReadSerializer,
    PermissionWriteSerializer,
    UserRoleReadSerializer,
    UserRoleWriteSerializer,
    RolePermissionReadSerializer,
    RolePermissionWriteSerializer,
    UserRolesQuerySerializer
)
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
from activity.event_service import record_activity_event

class RoleView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasKoraPermission
    ]

    required_permissions = {
        "GET": "roles.read",
        "POST": "roles.create",
    }

    def get(self, request):
        roles = Role.objects.all()

        serializer = RoleReadSerializer(roles, many=True)

        return Response(
            {
                "success": True,
                "data": serializer.data
            },
            status=status.HTTP_200_OK
        )

    @transaction.atomic
    def post(self, request):
        serializer = RoleWriteSerializer(data=request.data)

        if serializer.is_valid():
            role = serializer.save()

            # Record successful role creation.
            record_activity_event(
                event=ROLE_CREATED,
                actor_id=request.user.id,
                data={
                    "role_id": role.id,
                },
                after_commit=True,
            )

            return Response(
                {
                    "success": True,
                    "message": "Role created successfully.",
                    "data": RoleReadSerializer(role).data
                },
                status=status.HTTP_201_CREATED
            )

        return Response(
            {
                "success": False,
                "message": "Validation error.",
                "errors": serializer.errors
            },
            status=status.HTTP_400_BAD_REQUEST
        )


class RoleDetailView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasKoraPermission
    ]

    required_permissions = {
        "GET": "roles.read",
        "PUT": "roles.update",
        "PATCH": "roles.update",
        "DELETE": "roles.delete",
    }

    ACTIVITY_TRACKED_FIELDS = (
        "name",
        "description",
    )

    def get_object(self, role_id):
        try:
            return Role.objects.get(id=role_id)
        except Role.DoesNotExist:
            return None

    def get(self, request, role_id):
        role = self.get_object(role_id)

        if role is None:
            return Response(
                {
                    "success": False,
                    "message": "Role not found"
                },
                status=status.HTTP_404_NOT_FOUND
            )

        serializer = RoleReadSerializer(role)

        return Response(
            {
                "success": True,
                "data": serializer.data
            },
            status=status.HTTP_200_OK
        )

    def put(self, request, role_id):
        return self.update_role(request, role_id)

    def patch(self, request, role_id):
        return self.update_role(request, role_id, partial=True)

    @transaction.atomic
    def update_role(self, request, role_id, partial=False):
        try:
            role = Role.objects.select_for_update().get(
                id=role_id
            )

        except Role.DoesNotExist:
            return Response(
                {
                    "success": False,
                    "message": "Role not found"
                },
                status=status.HTTP_404_NOT_FOUND
            )

        serializer = RoleWriteSerializer(
            role,
            data=request.data,
            partial=partial
        )

        if serializer.is_valid():
            # Capture the original values of tracked fields.
            original_values = {
                field: getattr(role, field)
                for field in self.ACTIVITY_TRACKED_FIELDS
            }

            # Persist the validated role information.
            role = serializer.save()

            # Retrieve the effective persisted values.
            role.refresh_from_db(
                fields=self.ACTIVITY_TRACKED_FIELDS
            )

            # Identify fields that actually changed.
            modified_fields = [
                field
                for field in self.ACTIVITY_TRACKED_FIELDS
                if original_values[field] != getattr(role, field)
            ]

            # Record activity only when effective changes exist.
            if modified_fields:
                record_activity_event(
                    event=ROLE_UPDATED,
                    actor_id=request.user.id,
                    data={
                        "role_id": role.id,
                        "modified_fields": modified_fields,
                    },
                    after_commit=True,
                )

            return Response(
                {
                    "success": True,
                    "message": "Role updated successfully.",
                    "data": RoleReadSerializer(role).data
                },
                status=status.HTTP_200_OK
            )

        return Response(
            {
                "success": False,
                "message": "Validation error.",
                "errors": serializer.errors
            },
            status=status.HTTP_400_BAD_REQUEST
        )

    @transaction.atomic
    def delete(self, request, role_id):
        try:
            role = Role.objects.select_for_update().get(
                id=role_id
            )

        except Role.DoesNotExist:
            return Response(
                {
                    "success": False,
                    "message": "Role not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        # Preserve the role identifier before deletion.
        deleted_role_id = role.id

        # Delete the role from the identity database.
        role.delete()

        # Record successful role deletion.
        record_activity_event(
            event=ROLE_DELETED,
            actor_id=request.user.id,
            data={
                "role_id": deleted_role_id,
            },
            after_commit=True,
        )

        return Response(
            {
                "success": True,
                "message": "Role deleted successfully."
            },
            status=status.HTTP_200_OK
        )


class PermissionView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasKoraPermission
    ]

    required_permissions = {
        "GET": "permissions.read",
        "POST": "permissions.create",
    }

    def get(self, request):
        permissions = Permission.objects.all()

        serializer = PermissionReadSerializer(permissions, many=True)

        return Response(
            {
                "success": True,
                "data": serializer.data
            },
            status=status.HTTP_200_OK
        )

    @transaction.atomic
    def post(self, request):
        serializer = PermissionWriteSerializer(data=request.data)

        if serializer.is_valid():
            permission = serializer.save()

            # Record successful permission creation.
            record_activity_event(
                event=PERMISSION_CREATED,
                actor_id=request.user.id,
                data={
                    "permission_id": permission.id,
                },
                after_commit=True,
            )

            return Response(
                {
                    "success": True,
                    "message": "Permission created successfully.",
                    "data": PermissionReadSerializer(permission).data
                },
                status=status.HTTP_201_CREATED
            )

        return Response(
            {
                "success": False,
                "message": "Validation error.",
                "errors": serializer.errors
            },
            status=status.HTTP_400_BAD_REQUEST
        )


class PermissionDetailView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasKoraPermission
    ]

    required_permissions = {
        "GET": "permissions.read",
        "PUT": "permissions.update",
        "PATCH": "permissions.update",
        "DELETE": "permissions.delete",
    }

    ACTIVITY_TRACKED_FIELDS = (
        "name",
        "resource",
        "action",
        "description",
    )

    def get_object(self, permission_id):
        try:
            return Permission.objects.get(id=permission_id)
        except Permission.DoesNotExist:
            return None

    def get(self, request, permission_id):
        permission = self.get_object(permission_id)

        if permission is None:
            return Response(
                {
                    "success": False,
                    "message": "Permission not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        serializer = PermissionReadSerializer(permission)

        return Response(
            {
                "success": True,
                "data": serializer.data
            },
            status=status.HTTP_200_OK
        )

    def put(self, request, permission_id):
        return self.update_permission(request, permission_id)

    def patch(self, request, permission_id):
        return self.update_permission(request, permission_id, partial=True)

    @transaction.atomic
    def update_permission(self, request, permission_id, partial=False):
        try:
            permission = Permission.objects.select_for_update().get(
                id=permission_id
            )

        except Permission.DoesNotExist:
            return Response(
                {
                    "success": False,
                    "message": "Permission not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        serializer = PermissionWriteSerializer(
            permission,
            data=request.data,
            partial=partial
        )

        if serializer.is_valid():
            # Capture the original values of tracked fields.
            original_values = {
                field: getattr(permission, field)
                for field in self.ACTIVITY_TRACKED_FIELDS
            }

            # Persist the validated permission information.
            permission = serializer.save()

            # Retrieve the effective persisted values.
            permission.refresh_from_db(
                fields=self.ACTIVITY_TRACKED_FIELDS
            )

            # Identify fields that actually changed.
            modified_fields = [
                field
                for field in self.ACTIVITY_TRACKED_FIELDS
                if original_values[field] != getattr(permission, field)
            ]

            # Record activity only when effective changes exist.
            if modified_fields:
                record_activity_event(
                    event=PERMISSION_UPDATED,
                    actor_id=request.user.id,
                    data={
                        "permission_id": permission.id,
                        "modified_fields": modified_fields,
                    },
                    after_commit=True,
                )

            return Response(
                {
                    "success": True,
                    "message": "Permission updated successfully.",
                    "data": PermissionReadSerializer(permission).data
                },
                status=status.HTTP_200_OK
            )

        return Response(
            {
                "success": False,
                "message": "Validation error.",
                "errors": serializer.errors
            }
        )

    @transaction.atomic
    def delete(self, request, permission_id):
        try:
            permission = Permission.objects.select_for_update().get(
                id=permission_id
            )

        except Permission.DoesNotExist:
            return Response(
                {
                    "success": False,
                    "message": "Permission not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        # Preserve the permission identifier before deletion.
        deleted_permission_id = permission.id

        # Delete the permission from the identity database.
        permission.delete()

        # Record successful permission deletion.
        record_activity_event(
            event=PERMISSION_DELETED,
            actor_id=request.user.id,
            data={
                "permission_id": deleted_permission_id,
            },
            after_commit=True,
        )

        return Response(
            {
                "success": True,
                "message": "Permission deleted successfully."
            }
        )


class UserRoleView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasKoraPermission
    ]

    required_permissions = {
        "GET": "user_roles.read_any",
        "POST": "user_roles.assign",
    }

    def get(self, request):
        user_roles = UserRole.objects.all()

        serializer = UserRoleReadSerializer(user_roles, many=True)

        return Response(
            {
                "success": True,
                "data": serializer.data
            },
            status=status.HTTP_200_OK
        )

    @transaction.atomic
    def post(self, request):
        serializer = UserRoleWriteSerializer(data=request.data)

        if serializer.is_valid():
            user_role = serializer.save()

            # Record successful role assignment to a user.
            record_activity_event(
                event=USER_ROLE_ASSIGNED,
                actor_id=request.user.id,
                data={
                    "user_id": user_role.user_id,
                    "role_id": user_role.role_id,
                },
                after_commit=True,
            )

            return Response(
                {
                    "success": True,
                    "message": "Role assigned to user successfully.",
                    "data": UserRoleReadSerializer(user_role).data
                },
                status=status.HTTP_201_CREATED
            )

        return Response(
            {
                "success": False,
                "message": "Validation error.",
                "errors": serializer.errors
            },
            status=status.HTTP_400_BAD_REQUEST
        )


class UserRoleDetailView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasKoraPermission
    ]

    required_permissions = {
        "GET": "user_roles.read_any",
        "DELETE": "user_roles.remove",
    }

    def get_object(self, user_role_id):
        try:
            return UserRole.objects.get(id=user_role_id)
        except UserRole.DoesNotExist:
            return None

    def get(self, request, user_role_id):
        user_role = self.get_object(user_role_id)

        if user_role is None:
            return Response(
                {
                    "success": False,
                    "message": "User role assigment not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        serializer = UserRoleReadSerializer(user_role)

        return Response(
            {
                "success": True,
                "data": serializer.data
            },
            status=status.HTTP_200_OK
        )

    @transaction.atomic
    def delete(self, request, user_role_id):
        try:
            user_role = UserRole.objects.select_for_update().get(
                id=user_role_id
            )

        except UserRole.DoesNotExist:
            return Response(
                {
                    "success": False,
                    "message": "User role assigment not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        # Preserve the related identifiers before deletion.
        user_id = user_role.user_id
        role_id = user_role.role_id

        # Remove the user-role association.
        user_role.delete()

        # Record successful role removal from a user.
        record_activity_event(
            event=USER_ROLE_REMOVED,
            actor_id=request.user.id,
            data={
                "user_id": user_id,
                "role_id": role_id,
            },
            after_commit=True,
        )

        return Response(
            {
                "success": True,
                "message": "Role unassigned from user successfully"
            },
            status=status.HTTP_200_OK
        )


class RolePermissionView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasKoraPermission
    ]

    required_permissions = {
        "GET": "role_permissions.read",
        "POST": "role_permissions.assign",
    }

    def get(self, request):
        role_permissions = RolePermission.objects.all()

        serializer = RolePermissionReadSerializer(role_permissions, many=True)

        return Response(
            {
                "success": True,
                "data": serializer.data
            },
            status=status.HTTP_200_OK
        )

    @transaction.atomic
    def post(self, request):
        serializer = RolePermissionWriteSerializer(data=request.data)

        if serializer.is_valid():
            role_permission = serializer.save()

            # Record successful permission assignment to a role.
            record_activity_event(
                event=ROLE_PERMISSION_ASSIGNED,
                actor_id=request.user.id,
                data={
                    "role_id": role_permission.role_id,
                    "permission_id": role_permission.permission_id,
                },
                after_commit=True,
            )

            return Response(
                {
                    "success": True,
                    "message": "Permission assigned to role successfully.",
                    "data": RolePermissionReadSerializer(role_permission).data
                },
                status=status.HTTP_201_CREATED
            )

        return Response(
            {
                "success": False,
                "message": "Validation error.",
                "errors": serializer.errors
            },
            status=status.HTTP_400_BAD_REQUEST
        )


class RolePermissionDetailView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasKoraPermission
    ]

    required_permissions = {
        "GET": "role_permissions.read",
        "DELETE": "role_permissions.remove",
    }

    def get_object(self, role_permission_id):
        try:
            return RolePermission.objects.get(id=role_permission_id)
        except RolePermission.DoesNotExist:
            return None

    def get(self, request, role_permission_id):
        role_permission = self.get_object(role_permission_id)

        if role_permission is None:
            return Response(
                {
                    "success": False,
                    "message": "Role permission assigment not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        serializer = RolePermissionReadSerializer(role_permission)

        return Response(
            {
                "success": True,
                "data": serializer.data
            },
            status=status.HTTP_200_OK
        )

    @transaction.atomic
    def delete(self, request, role_permission_id):
        try:
            role_permission = (
                RolePermission.objects.select_for_update().get(
                    id=role_permission_id
                )
            )

        except RolePermission.DoesNotExist:
            return Response(
                {
                    "success": False,
                    "message": "Role permission assigment not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        # Preserve the related identifiers before deletion.
        role_id = role_permission.role_id
        permission_id = role_permission.permission_id

        # Remove the role-permission association.
        role_permission.delete()

        # Record successful permission removal from a role.
        record_activity_event(
            event=ROLE_PERMISSION_REMOVED,
            actor_id=request.user.id,
            data={
                "role_id": role_id,
                "permission_id": permission_id,
            },
            after_commit=True,
        )

        return Response(
            {
                "success": True,
                "message": "Permission unassigned from role successfully."
            },
            status=status.HTTP_200_OK
        )

class UserRolesQueryView(APIView):
    """
    Allow authorized users to retrieve the roles assigned to a user.

    Standard users may only retrieve their own roles.
    Administrators may retrieve roles assigned to other users.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request, user_id):
        # Retrieve only active users.
        try:
            user = User.objects.get(
                id=user_id,
                is_active=True
            )
        except User.DoesNotExist:
            return Response(
                {
                    "detail": "User not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        # Standard users may only consult their own roles.
        is_own_user = request.user.id == user.id

        # Administrators may consult roles assigned to other users.
        is_admin = request.user.roles.filter(
            name="ADMIN"
        ).exists()

        if not is_own_user and not is_admin:
            send_identity_event(
                user_id=request.user.id,
                event="access_denied",
                level="WARNING",
                metadata={
                    "source": "rbac_user_roles",
                    "reason": "unauthorized_role_access",
                    "method": request.method
                }
            )

            return Response(
                {
                    "detail": "You are not authorized to view this user's roles."
                },
                status=status.HTTP_403_FORBIDDEN
            )

        data = {
            "user_id": user.id,
            "roles": list(
                user.roles.values_list(
                    "name",
                    flat=True
                )
            )
        }

        serializer = UserRolesQuerySerializer(data)

        return Response(
            serializer.data,
            status=status.HTTP_200_OK
        )