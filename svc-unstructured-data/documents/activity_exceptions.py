import logging

from pymongo.errors import PyMongoError

from rest_framework import status
from rest_framework.exceptions import (
    AuthenticationFailed,
    NotAuthenticated,
    PermissionDenied,
    ParseError,
    UnsupportedMediaType,
    MethodNotAllowed,
    ValidationError,
)
from rest_framework.views import exception_handler
from rest_framework.response import Response

from .activity_parsers import ActivityRequestTooLargeError
from .activity_repository import (
    ActivityEventConflictError,
    ActivityStorageUnavailableError,
)


logger = logging.getLogger(__name__)


ACTIVITY_EXCEPTION_RESPONSES = {
    AuthenticationFailed: (
        "invalid_service_credentials",
        "Invalid service credentials.",
    ),
    NotAuthenticated: (
        "invalid_service_credentials",
        "Service authentication credentials are required.",
    ),
    PermissionDenied: (
        "unauthorized_event_source",
        "The service is not authorized to submit this activity event.",
    ),
    ParseError: (
        "invalid_activity_event",
        "The request contains invalid JSON.",
    ),
    UnsupportedMediaType: (
        "unsupported_media_type",
        "Only application/json is supported.",
    ),
    MethodNotAllowed: (
        "method_not_allowed",
        "The requested HTTP method is not supported.",
    ),
    ValidationError: (
        "invalid_activity_event",
        "The activity event does not match the required document contract.",
    ),
    ActivityRequestTooLargeError: (
        "activity_event_too_large",
        "The activity event request exceeds the allowed size.",
    ),
}


def activity_exception_handler(exc, context):
    """Return standardized and sanitized activity endpoint errors."""

    # Handle activity event identifier conflicts.
    if isinstance(exc, ActivityEventConflictError):
        return Response(
            {
                "success": False,
                "code": "activity_event_conflict",
                "message": (
                    "The event identifier already exists "
                    "with different content."
                ),
            },
            status=status.HTTP_409_CONFLICT,
        )

    # Handle MongoDB and activity storage failures.
    if isinstance(
        exc,
        (
            ActivityStorageUnavailableError,
            PyMongoError,
        ),
    ):
        logger.error(
            "Activity event persistence failed. "
            "Exception type: %s",
            type(exc).__name__,
        )

        return Response(
            {
                "success": False,
                "code": "activity_storage_unavailable",
                "message": (
                    "Activity event persistence "
                    "is currently unavailable."
                ),
            },
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    # Handle standard Django REST Framework exceptions.
    response = exception_handler(exc, context)

    # Handle unexpected internal errors.
    if response is None:
        logger.error(
            "Unexpected activity event processing error. "
            "Exception type: %s",
            type(exc).__name__,
        )

        return Response(
            {
                "success": False,
                "code": "internal_error",
                "message": (
                    "An unexpected error occurred while "
                    "processing the activity event."
                ),
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    # Standardize recognized HTTP exceptions.
    for exception_type, error_details in (
        ACTIVITY_EXCEPTION_RESPONSES.items()
    ):
        if isinstance(exc, exception_type):
            code, message = error_details

            response.data = {
                "success": False,
                "code": code,
                "message": message,
            }

            return response

    # Sanitize other framework-generated errors.
    response.data = {
        "success": False,
        "code": "request_error",
        "message": "The activity event request could not be processed.",
    }

    return response