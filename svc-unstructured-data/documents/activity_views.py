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
    ActivityQuerySerializer,
)
from .activity_exceptions import activity_exception_handler
from .activity_parsers import ActivityJSONParser
from .activity_repository import (
    store_activity_event,
    list_activity_events,
)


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
        "get",
        "post",
        "options",
    ]

    def get_exception_handler(self):
        """Use the activity-specific exception handler."""
        return activity_exception_handler

    def get(self, request):
        """Retrieve activity history using validated query filters."""

        serializer = ActivityQuerySerializer(
            data=request.query_params
        )

        if not serializer.is_valid():
            return Response(
                {
                    "success": False,
                    "code": "invalid_activity_query",
                    "message": "Invalid activity query parameters.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        filters = serializer.validated_data

        documents = list_activity_events(**filters)

        return Response(
            {
                "success": True,
                "code": "activity_events_retrieved",
                "message": "Activity events retrieved successfully.",
                "data": {
                    "count": len(documents),
                    "limit": filters["limit"],
                    "offset": filters["offset"],
                    "results": documents,
                },
            },
            status=status.HTTP_200_OK,
        )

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
        result = store_activity_event(validated_document)

        stored_document = result["document"]
        created = result["created"]

        return Response(
            {
                "success": True,
                "code": (
                    "activity_event_created"
                    if created
                    else "activity_event_already_exists"
                ),
                "message": (
                    "Activity event stored successfully."
                    if created
                    else "Activity event was already stored."
                ),
                "data": {
                    "id": stored_document["_id"],
                    "event_id": stored_document["event_id"],
                },
            },
            status=(
                status.HTTP_201_CREATED
                if created
                else status.HTTP_200_OK
            ),
        )