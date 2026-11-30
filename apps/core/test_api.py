from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse
from django.test import (
    Client,
    RequestFactory,
    SimpleTestCase,
    override_settings,
)
from django.urls import path
from django.views.decorators.http import require_POST

from apps.core.api.exceptions import APIError
from apps.core.api.responses import (
    api_error,
    api_success,
    get_request_id,
)


def success_view(request):
    return api_success(
        request,
        {"status": "ok"},
    )


def custom_error_view(request):
    raise APIError(
        code="INVALID_COLUMN",
        message="Kolom tidak valid",
        status=400,
    )


def forbidden_view(request):
    raise PermissionDenied()


def not_found_view(request):
    raise Http404("Private resource information")


def internal_error_view(request):
    raise RuntimeError("Sensitive internal information")


@require_POST
def post_view(request):
    return api_success(
        request,
        {"status": "accepted"},
    )


def html_view(request):
    return HttpResponse("<h1>HTML Page</h1>")


urlpatterns = [
    path("api/v1/test/success/", success_view),
    path("api/v1/test/error/", custom_error_view),
    path("api/v1/test/forbidden/", forbidden_view),
    path("api/v1/test/not-found/", not_found_view),
    path("api/v1/test/internal-error/", internal_error_view),
    path("api/v1/test/post/", post_view),
    path("html/", html_view),
    path("html/post/", post_view),
]


@override_settings(ROOT_URLCONF=__name__)
class SharedAPITests(SimpleTestCase):

    def setUp(self):
        self.factory = RequestFactory()

    def build_request(self):
        return self.factory.get("/api/v1/test/")

    def assert_api_error(self, response, status, code):
        self.assertEqual(response.status_code, status)

        self.assertEqual(
            response["Content-Type"],
            "application/json",
        )

        payload = response.json()

        self.assertEqual(
            set(payload),
            {"error"},
        )

        error = payload["error"]

        self.assertEqual(
            set(error),
            {"code", "message", "request_id"},
        )

        self.assertEqual(error["code"], code)

        self.assertEqual(
            error["request_id"],
            response["X-Request-ID"],
        )

        self.assertEqual(
            UUID(error["request_id"]).version,
            4,
        )

        self.assertEqual(
            response["Cache-Control"],
            "no-store",
        )

        return error

    def test_success_response(self):
        response = self.client.get(
            "/api/v1/test/success/"
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.json(),
            {"status": "ok"},
        )

        self.assertEqual(
            response["Content-Type"],
            "application/json",
        )

        self.assertEqual(
            UUID(response["X-Request-ID"]).version,
            4,
        )

        self.assertEqual(
            response["Cache-Control"],
            "no-store",
        )

    def test_success_status_codes(self):
        for status in (200, 201, 202):
            with self.subTest(status=status):
                response = api_success(
                    self.build_request(),
                    {"status": "ok"},
                    status=status,
                )

                self.assertEqual(
                    response.status_code,
                    status,
                )

    def test_json_data_serialization(self):
        request = self.build_request()

        resource_id = UUID(
            "00000000-0000-4000-8000-000000000001"
        )

        local_datetime = datetime(
            2026,
            11,
            30,
            8,
            0,
            tzinfo=timezone(timedelta(hours=7)),
        )

        response = api_success(
            request,
            {
                "id": resource_id,
                "amount": Decimal("1500000.00"),
                "datetime": local_datetime,
                "date": date(2026, 11, 30),
                "missing": None,
                "active": True,
            },
        )

        self.assertJSONEqual(
            response.content,
            {
                "id": str(resource_id),
                "amount": "1500000.00",
                "datetime": "2026-11-30T01:00:00Z",
                "date": "2026-11-30",
                "missing": None,
                "active": True,
            },
        )

    def test_invalid_success_status(self):
        with self.assertRaises(ValueError):
            api_success(
                self.build_request(),
                {"status": "ok"},
                status=400,
            )

    def test_naive_datetime_rejected(self):
        with self.assertRaises(ValueError):
            api_success(
                self.build_request(),
                {
                    "datetime": datetime(
                        2026,
                        11,
                        30,
                    )
                },
            )

    def test_non_finite_numbers_rejected(self):
        invalid_values = [
            float("nan"),
            float("inf"),
            float("-inf"),
            Decimal("NaN"),
            Decimal("Infinity"),
        ]

        for value in invalid_values:
            with self.subTest(value=str(value)):
                with self.assertRaises(ValueError):
                    api_success(
                        self.build_request(),
                        {"amount": value},
                    )

    def test_request_id_is_stable(self):
        request = self.build_request()

        first_id = get_request_id(request)
        second_id = get_request_id(request)

        self.assertEqual(first_id, second_id)

        self.assertEqual(
            UUID(first_id).version,
            4,
        )

        response = api_success(
            request,
            {"status": "ok"},
        )

        self.assertEqual(
            response["X-Request-ID"],
            first_id,
        )

    def test_custom_error_response(self):
        request = self.build_request()

        response = api_error(
            request,
            code="INVALID_COLUMN",
            message="Kolom tidak valid",
            status=400,
        )

        self.assertEqual(response.status_code, 400)

        self.assertJSONEqual(
            response.content,
            {
                "error": {
                    "code": "INVALID_COLUMN",
                    "message": "Kolom tidak valid",
                    "request_id": request.request_id,
                }
            },
        )

    def test_invalid_error_status(self):
        with self.assertRaises(ValueError):
            api_error(
                self.build_request(),
                status=200,
            )

    def test_invalid_api_exception_status(self):
        with self.assertRaises(ValueError):
            APIError(
                code="INVALID_ERROR",
                message="Invalid error.",
                status=200,
            )

    def test_unknown_api_endpoint(self):
        response = self.client.get(
            "/api/v1/unknown/"
        )

        self.assert_api_error(
            response,
            404,
            "NOT_FOUND",
        )

    def test_request_ids_are_server_generated(self):
        supplied_id = (
            "00000000-0000-4000-8000-000000000001"
        )

        first_response = self.client.get(
            "/api/v1/test/success/",
            HTTP_X_REQUEST_ID=supplied_id,
        )

        second_response = self.client.get(
            "/api/v1/test/success/",
            HTTP_X_REQUEST_ID=supplied_id,
        )

        first_id = first_response["X-Request-ID"]
        second_id = second_response["X-Request-ID"]

        self.assertNotEqual(first_id, supplied_id)
        self.assertNotEqual(second_id, supplied_id)
        self.assertNotEqual(first_id, second_id)

        self.assertEqual(UUID(first_id).version, 4)
        self.assertEqual(UUID(second_id).version, 4)

    def test_api_exception_handling(self):
        response = self.client.get(
            "/api/v1/test/error/"
        )

        error = self.assert_api_error(
            response,
            400,
            "INVALID_COLUMN",
        )

        self.assertEqual(
            error["message"],
            "Kolom tidak valid",
        )

    def test_permission_denied_handling(self):
        response = self.client.get(
            "/api/v1/test/forbidden/"
        )

        self.assert_api_error(
            response,
            403,
            "PERMISSION_DENIED",
        )

    def test_http404_handling(self):
        response = self.client.get(
            "/api/v1/test/not-found/"
        )

        self.assert_api_error(
            response,
            404,
            "NOT_FOUND",
        )

        self.assertNotContains(
            response,
            "Private resource information",
            status_code=404,
        )

    def test_method_not_allowed_handling(self):
        response = self.client.get(
            "/api/v1/test/post/"
        )

        self.assert_api_error(
            response,
            405,
            "METHOD_NOT_ALLOWED",
        )

        self.assertEqual(
            response["Allow"],
            "POST",
        )

    def test_api_csrf_failure(self):
        client = Client(
            enforce_csrf_checks=True
        )

        response = client.post(
            "/api/v1/test/post/"
        )

        self.assert_api_error(
            response,
            403,
            "CSRF_FAILED",
        )

    def test_internal_error_is_sanitized(self):
        with self.assertLogs(
            "apps.core.api.middleware",
            level="ERROR",
        ):
            response = self.client.get(
                "/api/v1/test/internal-error/"
            )

        self.assert_api_error(
            response,
            500,
            "INTERNAL_ERROR",
        )

        self.assertNotContains(
            response,
            "Sensitive internal information",
            status_code=500,
        )

        self.assertNotContains(
            response,
            "Traceback",
            status_code=500,
        )

    def test_html_response_unchanged(self):
        response = self.client.get(
            "/html/"
        )

        self.assertEqual(response.status_code, 200)

        self.assertContains(
            response,
            "<h1>HTML Page</h1>",
        )

        self.assertFalse(
            response.has_header("X-Request-ID")
        )

    def test_html_csrf_failure_unchanged(self):
        client = Client(
            enforce_csrf_checks=True
        )

        response = client.post(
            "/html/post/"
        )

        self.assertEqual(response.status_code, 403)

        self.assertTrue(
            response["Content-Type"].startswith(
                "text/html"
            )
        )

        self.assertFalse(
            response.has_header("X-Request-ID")
        )