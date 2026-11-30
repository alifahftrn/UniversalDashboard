from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser, Group
from django.http import Http404
from django.test import TestCase, override_settings
from django.urls import path
from django.views.decorators.http import require_GET

from apps.core.api.decorators import api_role_required
from apps.core.api.permissions import (
    get_scoped_object,
    scope_objects,
)
from apps.core.api.responses import api_success


User = get_user_model()


@api_role_required("Admin", "Editor", "Viewer")
@require_GET
def object_view(request, resource_id):
    resource = get_scoped_object(
        User.objects.all(),
        request.user,
        resource_id,
        owner_lookup="pk",
    )

    return api_success(
        request,
        {"id": resource.pk},
    )


urlpatterns = [
    path(
        "api/v1/test/objects/<int:resource_id>/",
        object_view,
    ),
]


@override_settings(ROOT_URLCONF=__name__)
class APIObjectPermissionTests(TestCase):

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

        cls.owner = User.objects.create_user(
            username="permission_owner",
        )

        cls.other = User.objects.create_user(
            username="permission_other",
        )

        cls.admin = User.objects.create_user(
            username="permission_admin",
        )

        cls.viewer = User.objects.create_user(
            username="permission_viewer",
        )

        cls.no_role = User.objects.create_user(
            username="permission_no_role",
        )

        cls.owner.groups.add(cls.editor_group)
        cls.other.groups.add(cls.editor_group)
        cls.admin.groups.add(cls.admin_group)
        cls.viewer.groups.add(cls.viewer_group)

    def test_owner_access_allowed(self):
        resource = get_scoped_object(
            User.objects.all(),
            self.owner,
            self.owner.pk,
            owner_lookup="pk",
        )

        self.assertEqual(
            resource.pk,
            self.owner.pk,
        )

    def test_other_owner_access_denied(self):
        with self.assertRaises(Http404):
            get_scoped_object(
                User.objects.all(),
                self.owner,
                self.other.pk,
                owner_lookup="pk",
            )

    def test_owner_list_is_filtered(self):
        queryset = scope_objects(
            User.objects.all(),
            self.owner,
            owner_lookup="pk",
        )

        self.assertCountEqual(
            queryset.values_list("pk", flat=True),
            [self.owner.pk],
        )

    def test_explicit_grant_allowed(self):
        resource = get_scoped_object(
            User.objects.all(),
            self.viewer,
            self.owner.pk,
            granted_ids=[self.owner.pk],
        )

        self.assertEqual(
            resource.pk,
            self.owner.pk,
        )

    def test_owned_and_granted_objects(self):
        queryset = scope_objects(
            User.objects.all(),
            self.owner,
            owner_lookup="pk",
            granted_ids=[self.other.pk],
        )

        self.assertCountEqual(
            queryset.values_list("pk", flat=True),
            [
                self.owner.pk,
                self.other.pk,
            ],
        )

    def test_database_grant_queryset(self):
        grants = User.objects.filter(
            pk=self.other.pk,
        ).values_list("pk", flat=True)

        queryset = scope_objects(
            User.objects.all(),
            self.owner,
            granted_ids=grants,
        )

        self.assertCountEqual(
            queryset.values_list("pk", flat=True),
            [self.other.pk],
        )

    def test_ungranted_object_denied(self):
        with self.assertRaises(Http404):
            get_scoped_object(
                User.objects.all(),
                self.viewer,
                self.other.pk,
                granted_ids=[self.owner.pk],
            )

    def test_default_deny(self):
        queryset = scope_objects(
            User.objects.all(),
            self.owner,
        )

        self.assertFalse(queryset.exists())

    def test_admin_no_automatic_bypass(self):
        with self.assertRaises(Http404):
            get_scoped_object(
                User.objects.all(),
                self.admin,
                self.owner.pk,
                owner_lookup="pk",
            )

    def test_anonymous_access_denied(self):
        queryset = scope_objects(
            User.objects.all(),
            AnonymousUser(),
            granted_ids=[self.owner.pk],
        )

        self.assertFalse(queryset.exists())

    def test_inactive_access_denied(self):
        self.owner.is_active = False

        queryset = scope_objects(
            User.objects.all(),
            self.owner,
            owner_lookup="pk",
        )

        self.assertFalse(queryset.exists())

    def test_no_role_access_denied(self):
        queryset = scope_objects(
            User.objects.all(),
            self.no_role,
            granted_ids=[self.owner.pk],
        )

        self.assertFalse(queryset.exists())

    def test_existing_queryset_scope_preserved(self):
        base_queryset = User.objects.filter(
            pk=self.owner.pk,
        )

        queryset = scope_objects(
            base_queryset,
            self.owner,
            granted_ids=[self.other.pk],
        )

        self.assertFalse(queryset.exists())

    def test_api_owner_access_allowed(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            f"/api/v1/test/objects/{self.owner.pk}/"
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertEqual(
            response.json(),
            {"id": self.owner.pk},
        )

    def test_api_private_resource_hidden(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            f"/api/v1/test/objects/{self.other.pk}/"
        )

        self.assertEqual(
            response.status_code,
            404,
        )

        error = response.json()["error"]

        self.assertEqual(
            error["code"],
            "NOT_FOUND",
        )

        self.assertEqual(
            error["request_id"],
            response["X-Request-ID"],
        )

    def test_private_and_missing_resource_same_error(self):
        self.client.force_login(self.owner)

        private_response = self.client.get(
            f"/api/v1/test/objects/{self.other.pk}/"
        )

        missing_response = self.client.get(
            "/api/v1/test/objects/0/"
        )

        self.assertEqual(
            private_response.status_code,
            404,
        )

        self.assertEqual(
            missing_response.status_code,
            404,
        )

        private_error = private_response.json()["error"]
        missing_error = missing_response.json()["error"]

        self.assertEqual(
            private_error["code"],
            missing_error["code"],
        )

        self.assertEqual(
            private_error["message"],
            missing_error["message"],
        )

    def test_api_anonymous_access_rejected(self):
        response = self.client.get(
            f"/api/v1/test/objects/{self.owner.pk}/"
        )

        self.assertEqual(
            response.status_code,
            401,
        )

        self.assertEqual(
            response.json()["error"]["code"],
            "AUTHENTICATION_REQUIRED",
        )