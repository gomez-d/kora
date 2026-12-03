from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission

from .activity_authentication import ActivityServicePrincipal


class IsActivityService(BasePermission):
    """Allow access only to authenticated activity event producers."""

    message = "The service is not authorized to submit activity events."
    code = "unauthorized_event_source"

    def has_permission(self, request, view):
        return (
            isinstance(request.user, ActivityServicePrincipal)
            and request.user.is_authenticated
        )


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