
import requests

from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import status
from rest_framework.exceptions import APIException

from django.http import HttpResponse
from django.conf import settings

from gateway.clients.base import forward_request
from gateway.permissions import IsAuthenticatedOrPublicRoute
from gateway.throttling import (
    LoginRateThrottle,
    RegistrationRateThrottle,
    RefreshRateThrottle,
    AuthenticatedUserRateThrottle,
    PasswordResetRequestRateThrottle,
    PasswordResetConfirmRateThrottle,
)
from gateway.clients.unstructured_data_client import send_gateway_event


def build_forward_headers(request):
    """
    Forward only explicitly allowed headers.

    Authentication must come from the validated Bearer token.
    Client-provided identity headers are never forwarded.
    """

    headers = {}

    authorization = request.headers.get("Authorization")
    content_type = request.headers.get("Content-Type")

    if authorization:
        headers["Authorization"] = authorization

    if content_type:
        headers["Content-Type"] = content_type

    # Forward the client IP obtained from the trusted connection.
    client_ip = request.META.get("REMOTE_ADDR")

    if client_ip:
        headers["X-Forwarded-For"] = client_ip

    return headers


class HealthCheckView(APIView):

    def get(self, request):
        return Response({
            "status": "ok",
            "service": "api_gateway"
        })


class BusinessProxyView(APIView):
    permission_classes = [IsAuthenticatedOrPublicRoute]

    def get_throttles(self):
        return [AuthenticatedUserRateThrottle()]

    def dispatch(self, request, *args, **kwargs):
        self.args = args
        self.kwargs = kwargs

        content_type = request.headers.get("Content-Type", "")

        # Handle multipart uploads without parsing or modifying
        # the original request body.
        if (
            request.method == "POST"
            and content_type.startswith("multipart/form-data")
        ):
            drf_request = self.initialize_request(
                request, *args, **kwargs
            )

            self.request = drf_request
            self.headers = self.default_response_headers

            try:
                self.initial(drf_request, *args, **kwargs)

            except APIException as exc:
                response = self.handle_exception(exc)

                return self.finalize_response(
                    drf_request,
                    response,
                    *args,
                    **kwargs
                )

            path = kwargs["path"]

            url = f"{settings.BUSINESS_SERVICE_URL}/api/{path}/"

            try:
                response = forward_request(
                    method="POST",
                    url=url,
                    headers=build_forward_headers(drf_request),
                    params=request.GET,
                    data=request.body,
                )

            except requests.RequestException:
                response = Response(
                    {"error": "Business service is unavailable"},
                    status=status.HTTP_503_SERVICE_UNAVAILABLE
                )

                return self.finalize_response(
                    drf_request,
                    response,
                    *args,
                    **kwargs
                )

            return HttpResponse(
                response.content,
                status=response.status_code,
                content_type=response.headers.get("Content-Type")
            )

        # Preserve the existing behavior for JSON and other requests.
        request = self.initialize_request(request, *args, **kwargs)
        self.request = request
        self.headers = self.default_response_headers

        try:
            self.initial(request, *args, **kwargs)
        except APIException as exc:
            response = self.handle_exception(exc)
            return self.finalize_response(
                request, response, *args, **kwargs
            )

        path = kwargs["path"]

        url = f"{settings.BUSINESS_SERVICE_URL}/api/{path}/"
        method = request.method
        headers = build_forward_headers(request)
        params = request.query_params
        json = request.data

        try:
            response = forward_request(
                method=method,
                url=url,
                headers=headers,
                params=params,
                json=json
            )

        except requests.RequestException:
            response = Response(
                {"error": "Business service is unavailable"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE
            )

            return self.finalize_response(
                request, response, *args, **kwargs
            )

        return HttpResponse(
            response.content,
            status=response.status_code,
            content_type=response.headers.get("Content-Type")
        )


class IdentityProxyView(APIView):
    permission_classes = [IsAuthenticatedOrPublicRoute]

    def throttled(self, request, wait):
        """
        Audit password recovery requests rejected by the Gateway.
        """
        path = self.kwargs.get("path", "").strip("/")

        recovery_sources = {
            "users/password-reset": "password_reset_request",
            "users/password-reset/confirm": "password_reset_confirm",
        }

        source = recovery_sources.get(path)

        if source:
            send_gateway_event(
                event="password_reset_rate_limited",
                level="WARNING",
                metadata={
                    "source": source,
                    "service": "api-gateway",
                    "reason": "rate_limit_exceeded",
                },
            )

        return super().throttled(request, wait)

    def get_throttles(self):
        path = self.kwargs.get("path", "").strip("/")

        if path == "users/login":
            throttle_classes = [LoginRateThrottle]

        elif path == "users/register":
            throttle_classes = [RegistrationRateThrottle]

        elif path == "users/token/refresh":
            throttle_classes = [RefreshRateThrottle]

        elif path == "users/password-reset":
            throttle_classes = [PasswordResetRequestRateThrottle]

        elif path == "users/password-reset/confirm":
            throttle_classes = [PasswordResetConfirmRateThrottle]

        else:
            throttle_classes = [AuthenticatedUserRateThrottle]

        return [throttle() for throttle in throttle_classes]

    def dispatch(self, request, *args, **kwargs):
        self.args = args
        self.kwargs = kwargs

        # Convert Django's request into a DRF Request.
        request = self.initialize_request(request, *args, **kwargs)
        self.request = request
        self.headers = self.default_response_headers

        try:
            self.initial(request, *args, **kwargs)
        except APIException as exc:
            response = self.handle_exception(exc)
            return self.finalize_response(
                request, response, *args, **kwargs
            )

        path = kwargs["path"]

        url = f"{settings.IDENTITY_SERVICE_URL}/api/{path}/"
        method = request.method
        headers = build_forward_headers(request)
        params = request.query_params
        json = request.data

        # Forward the incoming request to Identity.
        try:
            response = forward_request(
                method=method,
                url=url,
                headers=headers,
                params=params,
                json=json
            )

        except requests.RequestException:
            response = Response(
                {"error": "Identity service unavailable"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE
            )

            return self.finalize_response(
                request, response, *args, **kwargs
            )

        return HttpResponse(
            response.content,
            status=response.status_code,
            content_type=response.headers.get("Content-Type")
        )


class AIProxyView(APIView):
    permission_classes = [IsAuthenticatedOrPublicRoute]

    def get_throttles(self):
        return [AuthenticatedUserRateThrottle()]

    def dispatch(self, request, *args, **kwargs):

        # Handle multipart uploads before DRF parses the request body.
        if request.method == "POST":
            path = kwargs["path"].strip("/")
            content_type = request.headers.get("Content-Type", "")

            if content_type.startswith("multipart/form-data"):

                drf_request = self.initialize_request(
                    request, *args, **kwargs
                )

                self.request = drf_request
                self.headers = self.default_response_headers

                try:
                    self.initial(drf_request, *args, **kwargs)

                except APIException as exc:
                    response = self.handle_exception(exc)

                    return self.finalize_response(
                        drf_request,
                        response,
                        *args,
                        **kwargs
                    )

                if path.startswith("vision/"):
                    url = f"{settings.AI_SERVICE_URL}/{path}"
                else:
                    url = f"{settings.AI_SERVICE_URL}/ai/{path}"

                # Reject internal requests when the shared credential is missing.
                if not settings.AI_INTERNAL_SERVICE_TOKEN:
                    return self.finalize_response(
                        drf_request,
                        Response(
                            {"detail": "AI internal authentication is not configured."},
                            status=503,
                        ),
                        *args,
                        **kwargs,
                    )

                # Build the headers required for the multipart request.
                headers = build_forward_headers(drf_request)

                # Keep client credentials and IP information out of AI requests.
                # Preserve Content-Type for multipart image uploads.
                headers.pop("Authorization", None)
                headers.pop("X-Forwarded-For", None)

                # Authenticate the Gateway and forward the identity validated by JWT.
                # Never trust user identifiers supplied in client request headers.
                headers["X-Internal-Token"] = settings.AI_INTERNAL_SERVICE_TOKEN
                headers["X-User-ID"] = str(drf_request.user.user_id)

                try:
                    response = forward_request(
                        method="POST",
                        url=url,
                        headers=headers,
                        params=request.GET,
                        data=request.body,
                    )

                except requests.RequestException as exc:
                    print(
                        f"AI proxy connection error: "
                        f"{type(exc).__name__}: {exc}"
                    )

                    return HttpResponse(
                        '{"error":"AI service is unavailable"}',
                        status=503,
                        content_type="application/json",
                    )

                return HttpResponse(
                    response.content,
                    status=response.status_code,
                    content_type=response.headers.get(
                        "Content-Type",
                        "application/json",
                    ),
                )

        return super().dispatch(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        path = kwargs["path"].strip("/")
        url = f"{settings.AI_SERVICE_URL}/ai/{path}"

        # Reject internal requests when the shared service credential is missing.
        if not settings.AI_INTERNAL_SERVICE_TOKEN:
            return Response(
                {"detail": "AI internal authentication is not configured."},
                status=503
            )

        # Forward only the identity obtained from the validated JWT.
        # Authenticate the Gateway when communicating with the AI service.
        headers = build_forward_headers(request)

        # Do not forward client authentication credentials to the AI service.
        # The internal service token and validated UUID are sufficient.
        headers.pop("Authorization", None)
        headers.pop("X-Forwarded-For", None)

        headers["X-Internal-Token"] = settings.AI_INTERNAL_SERVICE_TOKEN
        headers["X-User-ID"] = str(request.user.user_id)
        try:
            response = forward_request(
                method="POST",
                url=url,
                headers=headers,
                params=request.query_params,
                json=request.data,
            )

        except requests.RequestException as exc:
            print(
                f"AI proxy connection error: "
                f"{type(exc).__name__}: {exc}"
            )

            return Response(
                {"error": "AI service is unavailable"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return HttpResponse(
            response.content,
            status=response.status_code,
            content_type=response.headers.get(
                "Content-Type",
                "application/json",
            ),
        )

    
    def get(self, request, *args, **kwargs):
        """
        Forward authenticated AI result queries to the AI microservice.
        """

        path = kwargs["path"].strip("/")

        # Only allow the result retrieval endpoint through GET.
        path_parts = path.split("/")

        if (
            len(path_parts) != 2
            or path_parts[0] != "results"
            or not path_parts[1]
        ):
            return Response(
                {"detail": "AI endpoint not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        # Reject requests when internal authentication is not configured.
        if not settings.AI_INTERNAL_SERVICE_TOKEN:
            return Response(
                {"detail": "AI internal authentication is not configured."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE
            )

        # The AI service registers this endpoint without an /ai prefix.
        url = f"{settings.AI_SERVICE_URL}/{path}"

        # Build headers using the authenticated Gateway request.
        headers = build_forward_headers(request)

        # Never forward client-provided identity or authentication headers.
        headers.pop("Authorization", None)
        headers.pop("X-Forwarded-For", None)

        # Replace untrusted values with the Gateway's verified identity.
        headers["X-Internal-Token"] = settings.AI_INTERNAL_SERVICE_TOKEN
        headers["X-User-ID"] = str(request.user.user_id)

        try:
            response = forward_request(
                method="GET",
                url=url,
                headers=headers,
                params={},
            )

        except requests.RequestException:
            return Response(
                {"detail": "AI service is unavailable."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE
            )

        # Preserve the response and HTTP status returned by svc-ai.
        return HttpResponse(
            response.content,
            status=response.status_code,
            content_type=response.headers.get(
                "Content-Type",
                "application/json"
            ),
        )

