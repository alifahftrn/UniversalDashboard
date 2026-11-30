
import json
from uuid import UUID

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.middleware.csrf import get_token
from django.test import Client, TestCase, override_settings
from django.urls import path
from django.views.decorators.http import (
    require_GET,
    require_http_methods,
)

from apps.core.api.decorators import api_role_required
from apps.core.api.exceptions import APIError
from apps.core.api.permissions import get_scoped_object
from apps.core.api.responses import api_success
from apps.core.api.validators import parse_json_body


User = get_user_model()


@require_GET
def csrf_view(request):
    get_token(request)

    return api_success(
        request,
        {"status": "ok"},
    )


@api_role_required("Admin", "Editor", "Viewer")
def read_resource(request, resource_id):
    granted_ids = []

    if request.user.groups.filter(
        name="SecurityTestReadGrant"
    ).exists():
        granted_ids = User.objects.filter(
            username="security_owner"
        ).values_list("pk", flat=True)

    resource = get_scoped_object(
        User.objects.all(),
        request.user,
        resource_id,
        owner_lookup="pk",
        granted_ids=granted_ids,
    )

    return api_success(
        request,
        {
            "id": resource.pk,
            "name": resource.first_name,
        },
    )


@api_role_required("Admin", "Editor")
def update_resource(request, resource_id):
    resource = get_scoped_object(
        User.objects.all(),
        request.user,
        resource_id,
        owner_lookup="pk",
    )

    payload = parse_json_body(request)

    if set(payload) != {"name"}:
        raise APIError(
            code="INVALID_REQUEST",
            message="Invalid resource fields.",
            status=400,
        )

    name = payload["name"]

    if (
        not isinstance(name, str)
        or not name.strip()
        or len(name) > 100
    ):
        raise APIError(
            code="INVALID_REQUEST",
            message="Invalid resource name.",
            status=400,
        )

    resource.first_name = name.strip()
    resource.save(update_fields=["first_name"])

    return api_success(
        request,
        {
            "id": resource.pk,
            "name": resource.first_name,
        },
    )


@require_http_methods(["GET", "PATCH"])
def resource_view(request, resource_id):
    if request.method == "GET":
        return read_resource(
            request,
            resource_id,
        )

    return update_resource(
        request,
        resource_id,
    )


urlpatterns = [
    path(
        "api/v1/test/security/csrf/",
        csrf_view,
    ),
    path(
        "api/v1/test/security/resources/<int:resource_id>/",
        resource_view,
    ),
]


@override_settings(ROOT_URLCONF=__name__)
class APISecurityIntegrationTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.admin_group, _ = Group.objects.get_or_create(
            name="Admin"
        )

        cls.editor_group, _ = Group.objects.get_or_create(
            name="Editor"
        )

        cls.viewer_group, _ = Group.objects.get_or_create(
            name="Viewer"
        )

        cls.read_grant_group = Group.objects.create(
            name="SecurityTestReadGrant"
        )

        cls.owner = User.objects.create_user(
            username="security_owner",
            first_name="Original Resource",
        )

        cls.other_editor = User.objects.create_user(
            username="security_other_editor",
            first_name="Other Resource",
        )

        cls.admin = User.objects.create_user(
            username="security_admin",
        )

        cls.viewer = User.objects.create_user(
            username="security_viewer",
        )

        cls.owner.groups.add(cls.editor_group)

        cls.other_editor.groups.add(
            cls.editor_group
        )

        cls.admin.groups.add(cls.admin_group)

        cls.viewer.groups.add(cls.viewer_group)

    def setUp(self):
        self.client = Client(
            enforce_csrf_checks=True
        )

        self.csrf_url = (
            "/api/v1/test/security/csrf/"
        )

        self.owner_url = (
            "/api/v1/test/security/resources/"
            f"{self.owner.pk}/"
        )

    def login(self, user):
        self.client.force_login(user)

    def csrf_token(self):
        response = self.client.get(
            self.csrf_url
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        return self.client.cookies[
            "csrftoken"
        ].value

    def patch_resource(self, payload, token=None):
        headers = {}

        if token is not None:
            headers["HTTP_X_CSRFTOKEN"] = token

        return self.client.patch(
            self.owner_url,
            data=json.dumps(payload),
            content_type="application/json",
            **headers,
        )

    def assert_api_error(self, response, status, code):
        self.assertEqual(
            response.status_code,
            status,
        )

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

        self.assertEqual(
            error["code"],
            code,
        )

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

        self.assertFalse(
            response.has_header("Location")
        )

    def assert_resource_unchanged(self):
        self.owner.refresh_from_db()

        self.assertEqual(
            self.owner.first_name,
            "Original Resource",
        )

    def test_anonymous_read_rejected(self):
        response = self.client.get(
            self.owner_url
        )

        self.assert_api_error(
            response,
            401,
            "AUTHENTICATION_REQUIRED",
        )

    def test_anonymous_write_with_csrf_rejected(self):
        token = self.csrf_token()

        response = self.patch_resource(
            {"name": "Unauthorized Update"},
            token=token,
        )

        self.assert_api_error(
            response,
            401,
            "AUTHENTICATION_REQUIRED",
        )

        self.assert_resource_unchanged()

    def test_viewer_write_rejected(self):
        self.login(self.viewer)

        token = self.csrf_token()

        response = self.patch_resource(
            {"name": "Unauthorized Update"},
            token=token,
        )

        self.assert_api_error(
            response,
            403,
            "PERMISSION_DENIED",
        )

        self.assert_resource_unchanged()

    def test_editor_private_resource_read_rejected(self):
        self.login(self.other_editor)

        response = self.client.get(
            self.owner_url
        )

        self.assert_api_error(
            response,
            404,
            "NOT_FOUND",
        )

    def test_admin_without_object_permission_rejected(self):
        self.login(self.admin)

        response = self.client.get(
            self.owner_url
        )

        self.assert_api_error(
            response,
            404,
            "NOT_FOUND",
        )

    def test_editor_private_resource_write_rejected(self):
        self.login(self.other_editor)

        token = self.csrf_token()

        response = self.patch_resource(
            {"name": "Unauthorized Update"},
            token=token,
        )

        self.assert_api_error(
            response,
            404,
            "NOT_FOUND",
        )

        self.assert_resource_unchanged()

    def test_missing_csrf_rejected(self):
        self.login(self.owner)

        response = self.patch_resource(
            {"name": "Unauthorized Update"}
        )

        self.assert_api_error(
            response,
            403,
            "CSRF_FAILED",
        )

        self.assert_resource_unchanged()

    def test_invalid_csrf_rejected(self):
        self.login(self.owner)

        token = self.csrf_token()

        invalid_token = (
            ("a" if token[0] != "a" else "b")
            + token[1:]
        )

        response = self.patch_resource(
            {"name": "Unauthorized Update"},
            token=invalid_token,
        )

        self.assert_api_error(
            response,
            403,
            "CSRF_FAILED",
        )

        self.assert_resource_unchanged()

    def test_ownership_manipulation_rejected(self):
        self.login(self.owner)

        token = self.csrf_token()

        response = self.patch_resource(
            {
                "name": "Changed Resource",
                "owner_id": self.other_editor.pk,
            },
            token=token,
        )

        self.assert_api_error(
            response,
            400,
            "INVALID_REQUEST",
        )

        self.assert_resource_unchanged()

    def test_malformed_json_rejected(self):
        self.login(self.owner)

        token = self.csrf_token()

        response = self.client.patch(
            self.owner_url,
            data='{"name":',
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
        )

        self.assert_api_error(
            response,
            400,
            "INVALID_REQUEST",
        )

        self.assert_resource_unchanged()

    def test_explicit_read_permission_allowed(self):
        self.other_editor.groups.add(
            self.read_grant_group
        )

        self.login(self.other_editor)

        response = self.client.get(
            self.owner_url
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            response.json(),
            {
                "id": self.owner.pk,
                "name": "Original Resource",
            },
        )

        self.assertEqual(
            response["Cache-Control"],
            "no-store",
        )

    def test_read_permission_does_not_allow_write(self):
        self.other_editor.groups.add(
            self.read_grant_group
        )

        self.login(self.other_editor)

        token = self.csrf_token()

        response = self.patch_resource(
            {"name": "Unauthorized Update"},
            token=token,
        )

        self.assert_api_error(
            response,
            404,
            "NOT_FOUND",
        )

        self.assert_resource_unchanged()

    def test_authorized_owner_write_succeeds(self):
        self.login(self.owner)

        token = self.csrf_token()

        response = self.patch_resource(
            {"name": "Updated Resource"},
            token=token,
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            response.json(),
            {
                "id": self.owner.pk,
                "name": "Updated Resource",
            },
        )

        self.owner.refresh_from_db()

        self.assertEqual(
            self.owner.first_name,
            "Updated Resource",
        )

    def test_unsupported_http_method_rejected(self):
        self.login(self.owner)

        token = self.csrf_token()

        response = self.client.delete(
            self.owner_url,
            HTTP_X_CSRFTOKEN=token,
        )

        self.assert_api_error(
            response,
            405,
            "METHOD_NOT_ALLOWED",
        )

        allowed = {
            method.strip()
            for method in response["Allow"].split(",")
        }

        self.assertEqual(
            allowed,
            {"GET", "PATCH"},
        )

        self.assert_resource_unchanged()

    def test_forged_request_id_ignored(self):
        self.login(self.other_editor)

        supplied_id = (
            "00000000-0000-4000-8000-000000000001"
        )

        response = self.client.get(
            self.owner_url,
            HTTP_X_REQUEST_ID=supplied_id,
        )

        self.assert_api_error(
            response,
            404,
            "NOT_FOUND",
        )

        self.assertNotEqual(
            response["X-Request-ID"],
            supplied_id,
        )
