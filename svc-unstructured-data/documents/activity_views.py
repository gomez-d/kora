from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .activity_authentication import ActivityServiceAuthentication
from .activity_permissions import (
    IsActivityService,
    validate_activity_event_source,
)
from .activity_serializers import (
    ActivityEventSerializer,
    ActivityEventTooLargeError,
)
from .activity_exceptions import activity_exception_handler
from .activity_parsers import ActivityJSONParser


class ActivityEventCreateView(APIView):
    """Receive activity events from authorized internal services."""

    authentication_classes = [
        ActivityServiceAuthentication,
    ]

    permission_classes = [
        IsActivityService,
    ]

    parser_classes = [
        ActivityJSONParser,
    ]

    http_method_names = [
        "post",
        "options",
    ]

    def get_exception_handler(self):
        """Use the activity-specific exception handler."""
        return activity_exception_handler

    def post(self, request):
        document = request.data

        serializer = ActivityEventSerializer(
            data=document
        )

        try:
            serializer.is_valid(raise_exception=True)

        except ActivityEventTooLargeError:
            return Response(
                {
                    "success": False,
                    "code": "activity_event_too_large",
                    "message": (
                        "The activity event exceeds "
                        "the allowed size limits."
                    ),
                },
                status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )

        except ValidationError:
            return Response(
                {
                    "success": False,
                    "code": "invalid_activity_event",
                    "message": (
                        "The activity event does not match "
                        "the required document contract."
                    ),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        validated_document = serializer.validated_data

        validate_activity_event_source(
            request.user,
            validated_document,
        )

        # Persistence will be integrated in a subsequent subtask.
        # Do not acknowledge storage before it actually occurs.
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