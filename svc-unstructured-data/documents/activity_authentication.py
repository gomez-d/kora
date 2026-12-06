from hmac import compare_digest

from django.conf import settings

from rest_framework.authentication import (
    BaseAuthentication,
    get_authorization_header,
)
from rest_framework.exceptions import AuthenticationFailed


class ActivityServicePrincipal:
    """Represents an authenticated activity event producer."""

    def __init__(self, service_name):
        self.service_name = service_name

    @property
    def is_authenticated(self):
        return True

    @property
    def is_anonymous(self):
        return False


class ActivityServiceAuthentication(BaseAuthentication):
    """Authenticate internal activity event producers."""

    def authenticate(self, request):
        authorization = get_authorization_header(request).split()

        if (
            len(authorization) != 2
            or authorization[0].lower() != b"bearer"
        ):
            raise AuthenticationFailed(
                "Invalid service credentials.",
                code="invalid_service_credentials",
            )

        provided_token = authorization[1]

        if compare_digest(
            provided_token,
            settings.ACTIVITY_QUERY_TOKEN.encode("utf-8"),
        ):
            principal = ActivityServicePrincipal(
                service_name="activity-query"
            )

            return principal, None

        for service_name, expected_token in (
            settings.ACTIVITY_SERVICE_TOKENS.items()
        ):
            if compare_digest(
                provided_token,
                expected_token.encode("utf-8"),
            ):
                principal = ActivityServicePrincipal(
                    service_name=service_name
                )

                return principal, None

        raise AuthenticationFailed(
            "Invalid service credentials.",
            code="invalid_service_credentials",
        )

    def authenticate_header(self, request):
        return "Bearer"