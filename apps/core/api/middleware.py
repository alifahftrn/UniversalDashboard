import logging
from uuid import uuid4

from django.core.exceptions import (
    BadRequest,
    PermissionDenied,
    SuspiciousOperation,
)
from django.http import Http404
from django.http.multipartparser import MultiPartParserError
from django.views.csrf import csrf_failure as django_csrf_failure

from .exceptions import APIError
from .responses import api_error


logger = logging.getLogger(__name__)


def is_api_request(request):
    return (
        request.path_info == "/api/v1"
        or request.path_info.startswith("/api/v1/")
    )


class APIMiddleware:

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not is_api_request(request):
            return self.get_response(request)

        request.request_id = str(uuid4())

        response = self.get_response(request)

        if (
            response.status_code >= 400
            and not getattr(response, "_uds_api_error", False)
        ):
            original_response = response

            response = api_error(
                request,
                status=original_response.status_code,
            )

            for header in (
                "Allow",
                "Retry-After",
                "WWW-Authenticate",
                "Vary",
            ):
                if original_response.has_header(header):
                    response[header] = original_response[header]

            response.cookies.update(
                original_response.cookies
            )

        response["X-Request-ID"] = request.request_id
        response["Cache-Control"] = "no-store"

        return response

    def process_exception(self, request, exception):
        if not is_api_request(request):
            return None

        if isinstance(exception, APIError):
            return api_error(
                request,
                code=exception.code,
                message=exception.message,
                status=exception.status,
            )

        if isinstance(exception, Http404):
            return api_error(
                request,
                status=404,
            )

        if isinstance(exception, PermissionDenied):
            return api_error(
                request,
                status=403,
            )

        if isinstance(
            exception,
            (
                BadRequest,
                SuspiciousOperation,
                MultiPartParserError,
            ),
        ):
            return None

        logger.error(
            "Unhandled API exception. request_id=%s",
            request.request_id,
        )

        return api_error(
            request,
            status=500,
        )


def csrf_failure(request, reason=""):
    if is_api_request(request):
        return api_error(
            request,
            code="CSRF_FAILED",
            message="CSRF verification failed.",
            status=403,
        )

    return django_csrf_failure(
        request,
        reason=reason,
    )