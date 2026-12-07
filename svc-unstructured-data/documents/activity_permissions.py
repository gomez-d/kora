from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission

from .activity_authentication import ActivityServicePrincipal


class IsActivityService(BasePermission):
    """Authorize activity history read and write operations."""

    message = "The service is not authorized for this operation."
    code = "unauthorized_event_source"

    def has_permission(self, request, view):
        principal = request.user

        if (
            not isinstance(principal, ActivityServicePrincipal)
            or not principal.is_authenticated
        ):
            return False

        if request.method == "GET":
            return principal.service_name == "activity-query"

        if request.method == "POST":
            return principal.service_name in {
                "svc-identity",
                "svc-business",
                "svc-ai",
            }

        return True


def validate_activity_event_source(principal, document):
    """Ensure that the event source matches the authenticated service."""

    if (
        not isinstance(principal, ActivityServicePrincipal)
        or not principal.is_authenticated
        or principal.service_name != document.get("service")
    ):
        raise PermissionDenied(
            "The event source does not match the authenticated service.",
            code="unauthorized_event_source",
        )