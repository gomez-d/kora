"""HTTP client for delivering Identity activity events."""

import logging

import requests

from django.conf import settings
from requests.exceptions import (
    ConnectionError,
    RequestException,
    Timeout,
)


logger = logging.getLogger(__name__)

ACTIVITY_EVENT_ENDPOINT = "/api/documents/activity-events/"
REQUEST_TIMEOUT = 2

SUCCESS_RESPONSE_CODES = {
    200: "activity_event_already_exists",
    201: "activity_event_created",
}

ERROR_RESPONSE_CODES = {
    400: "invalid_activity_event",
    401: "invalid_service_credentials",
    403: "unauthorized_event_source",
    405: "method_not_allowed",
    409: "activity_event_conflict",
    413: "activity_event_too_large",
    415: "unsupported_media_type",
    500: "internal_error",
    503: "activity_storage_unavailable",
}


def _delivery_failure(error, status_code=None):
    """Return a controlled delivery failure without exposing sensitive data."""

    logger.warning(
        "Identity activity event delivery failed. "
        "Error: %s. HTTP status: %s.",
        error,
        status_code,
    )

    return {
        "success": False,
        "error": error,
        "status_code": status_code,
    }


def _validate_success_response(response, document):
    """Verify that the receiver confirmed the expected activity event."""

    try:
        response_data = response.json()

    except ValueError:
        return False

    if not isinstance(response_data, dict):
        return False

    if response_data.get("success") is not True:
        return False

    expected_code = SUCCESS_RESPONSE_CODES.get(
        response.status_code
    )

    if response_data.get("code") != expected_code:
        return False

    stored_data = response_data.get("data")

    if not isinstance(stored_data, dict):
        return False

    if stored_data.get("event_id") != document.get("event_id"):
        return False

    document_id = stored_data.get("id")

    if (
        not isinstance(document_id, str)
        or len(document_id) != 24
        or any(
            char not in "0123456789abcdefABCDEF"
            for char in document_id
        )
    ):
        return False

    return True


def send_activity_event(document):
    """Send an activity event using best-effort delivery."""

    if not isinstance(document, dict):
        return _delivery_failure("invalid_document")

    if not document.get("event_id"):
        return _delivery_failure("invalid_document")

    base_url = (
        getattr(settings, "UNSTRUCTURED_DATA_SERVICE_URL", "")
        or ""
    ).rstrip("/")

    token = getattr(settings, "ACTIVITY_IDENTITY_TOKEN", "")

    if not base_url:
        return _delivery_failure("service_not_configured")

    if not token:
        return _delivery_failure(
            "authentication_not_configured"
        )

    url = f"{base_url}{ACTIVITY_EVENT_ENDPOINT}"

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

    try:
        response = requests.post(
            url,
            json=document,
            headers=headers,
            timeout=REQUEST_TIMEOUT,
            allow_redirects=False,
        )

        if response.status_code in SUCCESS_RESPONSE_CODES:
            if not _validate_success_response(response, document):
                return _delivery_failure(
                    "invalid_success_response",
                    response.status_code,
                )

            return {
                "success": True,
                "code": SUCCESS_RESPONSE_CODES[
                    response.status_code
                ],
                "status_code": response.status_code,
                "event_id": document["event_id"],
            }

        error = ERROR_RESPONSE_CODES.get(
            response.status_code,
            "unexpected_response",
        )

        return _delivery_failure(
            error,
            response.status_code,
        )

    except Timeout:
        return _delivery_failure("timeout")

    except ConnectionError:
        return _delivery_failure("service_unavailable")

    except RequestException:
        return _delivery_failure("communication_error")

    except (ValueError, TypeError):
        return _delivery_failure("invalid_document")