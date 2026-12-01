
import os
import secrets
from uuid import UUID

from fastapi import Header, HTTPException, status


def validate_internal_request(
    x_internal_token: str | None = Header(default=None),
    x_user_id: str | None = Header(default=None)
) -> str:
    """
    Validate trusted requests forwarded by the API Gateway.

    Return the user identifier only after verifying the
    internal service token and UUID format.
    """

    # Read the shared credential from the service environment.
    expected_token = os.getenv("AI_INTERNAL_SERVICE_TOKEN")

    # Reject requests when internal authentication is not configured.
    if not expected_token:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Internal authentication is not configured."
        )

    # Reject requests without a matching internal service token.
    if not x_internal_token or not secrets.compare_digest(
        x_internal_token,
        expected_token
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized internal request."
        )

    # Validate the forwarded user identifier before trusting it.
    try:
        user_id = str(UUID(x_user_id))
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid authenticated user identifier."
        )

    return user_id
