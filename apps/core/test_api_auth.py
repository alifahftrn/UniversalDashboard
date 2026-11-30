import json

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.middleware.csrf import get_token
from django.test import (
    Client,
    RequestFactory,
    TestCase,
    override_settings,
)
from django.urls import path
from django.views.decorators.http import require_GET, require_POST

from apps.core.api.decorators import api_role_required
from apps.core.api.exceptions import APIError
from apps.core.api.responses import api_success
from apps.core.api.validators import (
    MAX_JSON_BODY_BYTES,
    parse_json_body,
)


User = get_user_model()


@api_role_required("Admin")
@require_GET
def admin_view(request):
    get_token(request)

    return api_success(
        request,
        {"status": "ok"},
    )


@api_role_required("Admin", "Editor")
@require_GET
def analytics_view(request):
    return api_success(
        request,
        {"status": "ok"},
    )


@api_role_required("Admin", "Editor", "Viewer")
@require_GET
def dashboard_view(request):
    return api_success(
        request,
        {"status": "ok"},
    )


@api_role_required("Admin")
@require_POST
def json_view(request):
    payload = parse_json_body(request)

    return api_success(
        request,
        payload,
    )


urlpatterns = [
    path("api/v1/test/admin/", admin_view),
    path("api/v1/test/analytics/", analytics_view),
    path("api/v1/test/dashboard/", dashboard_view),
    path("api/v1/test/json/", json_view),
]


@override_settings(ROOT_URLCONF=__name__)
class APIAuthorizationTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.users = {}

        for role in ["Admin", "Editor", "Viewer"]:
            group, _ = Group.objects.get_or_create(
                name=role
            )

            user = User.objects.create_user(
                username=f"{role.lower()}_api_test",
                password="TestPassword123!",
            )

            user.groups.add(group)

            cls.users[role] = user

        cls.no_role_user = User.objects.create_user(
            username="no_role_api_test",
        )

        cls.superuser = User.objects.create_superuser(
            username="superuser_api_test",
            password="TestPassword123!",
        )

    def setUp(self):
        self.factory = RequestFactory()

        self.admin_url = "/api/v1/test/admin/"
        self.analytics_url = "/api/v1/test/analytics/"
        self.dashboard_url = "/api/v1/test/dashboard/"
        self.json_url = "/api/v1/test/json/"

    def assert_api_error(self, response, status, code):
        self.assertEqual(response.status_code, status)

        self.assertEqual(
            response["Content-Type"],
            "application/json",
        )

        error = response.json()["error"]

        self.assertEqual(
            error["code"],
            code,
        )

        self.assertEqual(
            error["request_id"],
            response["X-Request-ID"],
        )

    def test_anonymous_user_rejected(self):
        response = self.client.get(self.admin_url)

        self.assert_api_error(
            response,
            401,
            "AUTHENTICATION_REQUIRED",
        )

        self.assertFalse(
            response.has_header("Location")
        )

    def test_admin_access_allowed(self):
        self.client.force_login(
            self.users["Admin"]
        )

        response = self.client.get(self.admin_url)

        self.assertEqual(response.status_code, 200)

    def test_editor_denied_admin_access(self):
        self.client.force_login(
            self.users["Editor"]
        )

        response = self.client.get(self.admin_url)

        self.assert_api_error(
            response,
            403,
            "PERMISSION_DENIED",
        )

    def test_viewer_denied_admin_access(self):
        self.client.force_login(
            self.users["Viewer"]
        )

        response = self.client.get(self.admin_url)

        self.assert_api_error(
            response,
            403,
            "PERMISSION_DENIED",
        )

    def test_editor_analytics_access(self):
        self.client.force_login(
            self.users["Editor"]
        )

        response = self.client.get(
            self.analytics_url
        )

        self.assertEqual(response.status_code, 200)

    def test_viewer_denied_analytics_access(self):
        self.client.force_login(
            self.users["Viewer"]
        )

        response = self.client.get(
            self.analytics_url
        )

        self.assert_api_error(
            response,
            403,
            "PERMISSION_DENIED",
        )

    def test_dashboard_role_access(self):
        for role, user in self.users.items():
            with self.subTest(role=role):
                self.client.force_login(user)

                response = self.client.get(
                    self.dashboard_url
                )

                self.assertEqual(
                    response.status_code,
                    200,
                )

    def test_no_role_user_rejected(self):
        self.client.force_login(
            self.no_role_user
        )

        response = self.client.get(
            self.dashboard_url
        )

        self.assert_api_error(
            response,
            403,
            "PERMISSION_DENIED",
        )

    def test_superuser_access(self):
        self.client.force_login(
            self.superuser
        )

        response = self.client.get(
            self.admin_url
        )

        self.assertEqual(response.status_code, 200)

    def test_inactive_user_rejected(self):
        user = self.users["Admin"]
        user.is_active = False

        request = self.factory.get(
            self.admin_url
        )

        request.user = user

        with self.assertRaises(APIError) as context:
            admin_view(request)

        self.assertEqual(
            context.exception.status,
            403,
        )

    def test_invalid_role_configuration(self):
        with self.assertRaises(ValueError):
            api_role_required("UnknownRole")

    def test_empty_role_configuration(self):
        with self.assertRaises(ValueError):
            api_role_required()

    def test_invalid_http_method(self):
        self.client.force_login(
            self.users["Admin"]
        )

        response = self.client.get(
            self.json_url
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

    def test_missing_csrf_token_rejected(self):
        client = Client(
            enforce_csrf_checks=True
        )

        client.force_login(
            self.users["Admin"]
        )

        response = client.post(
            self.json_url,
            data=json.dumps({"name": "Dataset"}),
            content_type="application/json",
        )

        self.assert_api_error(
            response,
            403,
            "CSRF_FAILED",
        )

    def test_valid_csrf_and_json(self):
        client = Client(
            enforce_csrf_checks=True
        )

        client.force_login(
            self.users["Admin"]
        )

        client.get(self.admin_url)

        csrf_token = client.cookies[
            "csrftoken"
        ].value

        payload = {
            "name": "Dataset Penjualan",
            "limit": 100,
        }

        response = client.post(
            self.json_url,
            data=json.dumps(payload),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.json(),
            payload,
        )

    def test_invalid_content_type(self):
        self.client.force_login(
            self.users["Admin"]
        )

        response = self.client.post(
            self.json_url,
            data="invalid",
            content_type="text/plain",
        )

        self.assert_api_error(
            response,
            400,
            "INVALID_REQUEST",
        )

    def test_invalid_json_body(self):
        self.client.force_login(
            self.users["Admin"]
        )

        for body in (
            b'{"name":',
            b"",
            b'{"name":"\xff"}',
        ):
            with self.subTest(body=body):
                response = self.client.post(
                    self.json_url,
                    data=body,
                    content_type="application/json",
                )

                self.assert_api_error(
                    response,
                    400,
                    "INVALID_REQUEST",
                )

    def test_non_object_json_rejected(self):
        self.client.force_login(
            self.users["Admin"]
        )

        for body in (
            "[]",
            "null",
            "123",
            '"dataset"',
        ):
            with self.subTest(body=body):
                response = self.client.post(
                    self.json_url,
                    data=body,
                    content_type="application/json",
                )

                self.assert_api_error(
                    response,
                    400,
                    "INVALID_REQUEST",
                )

    def test_ambiguous_json_rejected(self):
        self.client.force_login(
            self.users["Admin"]
        )

        for body in (
            '{"limit":10,"limit":100}',
            '{"value":NaN}',
            '{"value":Infinity}',
            '{"value":-Infinity}',
            '{"value":1e999}',
        ):
            with self.subTest(body=body):
                response = self.client.post(
                    self.json_url,
                    data=body,
                    content_type="application/json",
                )

                self.assert_api_error(
                    response,
                    400,
                    "INVALID_REQUEST",
                )

    def test_oversized_json_rejected(self):
        self.client.force_login(
            self.users["Admin"]
        )

        payload = {
            "value": "x" * MAX_JSON_BODY_BYTES
        }

        response = self.client.post(
            self.json_url,
            data=json.dumps(payload),
            content_type="application/json",
        )

        self.assert_api_error(
            response,
            400,
            "INVALID_REQUEST",
        )