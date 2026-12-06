"""HTTP client for delivering AI activity events."""

import logging
import os

from pathlib import Path

import httpx


logger = logging.getLogger(__name__)


# Activity service configuration.

DEFAULT_ACTIVITY_TOKEN_FILE = "/run/secrets/activity_ai_token"

ACTIVITY_EVENT_ENDPOINT = "/api/documents/activity-events/"

REQUEST_TIMEOUT_SECONDS = 2.0


# Authorized successful responses.

SUCCESS_RESPONSE_CODES = {
    200: "activity_event_already_exists",
    201: "activity_event_created",
}


# Expected error responses.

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


def _get_activity_token():
    """Load the AI activity token from a secret file or environment."""

    configured_token_file = os.getenv(
        "ACTIVITY_AI_TOKEN_FILE"
    )

    token_file = Path(
        configured_token_file or DEFAULT_ACTIVITY_TOKEN_FILE
    )

    try:
        if token_file.is_file():
            return token_file.read_text(
                encoding="utf-8"
            ).strip()

    except (OSError, UnicodeError):
        logger.warning(
            "Unable to read the AI activity token file."
        )

        return ""

    # Do not fall back when an explicit secret file was configured.
    if configured_token_file:
        return ""

    return os.getenv(
        "ACTIVITY_AI_TOKEN",
        "",
    ).strip()


def _delivery_failure(error, status_code=None):
    """Build a standardized activity delivery failure."""

    logger.warning(
        "AI activity event delivery failed: %s.",
        error,
    )

    return {
        "success": False,
        "error": error,
        "status_code": status_code,
    }


def _validate_success_response(response, event_id):
    """Validate a successful response from Unstructured Data."""

    try:
        payload = response.json()

    except (ValueError, TypeError):
        return False

    if not isinstance(payload, dict):
        return False

    if payload.get("success") is not True:
        return False

    expected_code = SUCCESS_RESPONSE_CODES.get(
        response.status_code
    )

    if payload.get("code") != expected_code:
        return False

    data = payload.get("data")

    if not isinstance(data, dict):
        return False

    if data.get("event_id") != event_id:
        return False

    document_id = data.get("id")

    if not isinstance(document_id, str):
        return False

    if len(document_id) != 24:
        return False

    if not all(
        character in "0123456789abcdefABCDEF"
        for character in document_id
    ):
        return False

    return True


def send_activity_event(document):
    """
    Deliver an activity event to Unstructured Data.

    Delivery failures must not interrupt the primary AI operation.
    """

    if (
        not isinstance(document, dict)
        or not document.get("event_id")
    ):
        return _delivery_failure(
            "invalid_document"
        )

    event_id = document["event_id"]

    # Resolve the destination service.

    base_url = os.getenv(
        "UNSTRUCTURED_DATA_SERVICE_URL",
        "",
    ).strip().rstrip("/")

    if not base_url:
        return _delivery_failure(
            "service_not_configured"
        )

    # Resolve the dedicated activity token.

    token = _get_activity_token()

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
        response = httpx.post(
            url,
            json=document,
            headers=headers,
            timeout=REQUEST_TIMEOUT_SECONDS,
            follow_redirects=False,
        )

    except httpx.TimeoutException:
        return _delivery_failure(
            "timeout"
        )

    except httpx.ConnectError:
        return _delivery_failure(
            "service_unavailable"
        )

    except httpx.RequestError:
        return _delivery_failure(
            "communication_error"
        )

    except httpx.InvalidURL:
        return _delivery_failure(
            "service_not_configured"
        )

    except (ValueError, TypeError):
        return _delivery_failure(
            "invalid_document"
        )

    status_code = response.status_code

    # Validate successful creation or idempotent delivery.

    if status_code in SUCCESS_RESPONSE_CODES:
        if not _validate_success_response(
            response,
            event_id,
        ):
            return _delivery_failure(
                "invalid_service_response",
                status_code=status_code,
            )

        return {
            "success": True,
            "code": SUCCESS_RESPONSE_CODES[status_code],
            "status_code": status_code,
            "event_id": event_id,
        }

    # Normalize unsuccessful HTTP responses.

    error = ERROR_RESPONSE_CODES.get(
        status_code,
        "unexpected_response",
    )

    return _delivery_failure(
        error,
        status_code=status_code,
    )