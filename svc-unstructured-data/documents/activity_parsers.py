from io import BytesIO

from rest_framework.exceptions import APIException
from rest_framework.parsers import JSONParser


MAX_ACTIVITY_REQUEST_SIZE = 16 * 1024


class ActivityRequestTooLargeError(APIException):
    """Raised when the HTTP request exceeds the allowed size."""

    status_code = 413
    default_detail = "The activity event request exceeds the allowed size."
    default_code = "activity_event_too_large"


class ActivityJSONParser(JSONParser):
    """Parse activity event requests with a bounded body size."""

    def parse(
        self,
        stream,
        media_type=None,
        parser_context=None,
    ):
        body = stream.read(MAX_ACTIVITY_REQUEST_SIZE + 1)

        if len(body) > MAX_ACTIVITY_REQUEST_SIZE:
            raise ActivityRequestTooLargeError()

        return super().parse(
            BytesIO(body),
            media_type=media_type,
            parser_context=parser_context,
        )