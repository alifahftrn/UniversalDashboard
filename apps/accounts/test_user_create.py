
from unittest.mock import patch

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.models import Group
from django.db import IntegrityError
from django.test import Client, TestCase
from django.urls import reverse


User = get_user_model()


class CreateUserTests(TestCase):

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

        cls.superuser = User.objects.create_superuser(
            username="create_test_superuser",
            password="Super!Cedar92#Orbit",
        )

        cls.admin = User.objects.create_user(
            username="create_test_admin",
        )

        cls.editor = User.objects.create_user(
            username="create_test_editor",
        )

        cls.viewer = User.objects.create_user(
            username="create_test_viewer",
        )

        cls.no_role = User.objects.create_user(
            username="create_test_no_role",
        )

        cls.admin.groups.add(cls.admin_group)
        cls.editor.groups.add(cls.editor_group)
        cls.viewer.groups.add(cls.viewer_group)

    def setUp(self):
        self.url = reverse("core:user-create")
        self.settings_url = reverse("core:settings")

        self.payload = {
            "first_name": "Test",
            "last_name": "Account",
            "username": "new_test_account",
            "email": "test@example.com",
            "role": "Editor",
            "password1": "Violet!Cedar92#Orbit",
            "password2": "Violet!Cedar92#Orbit",
            "is_active": "on",
        }

    def assert_user_not_created(self):
        self.assertFalse(
            User.objects.filter(
                username=self.payload["username"]
            ).exists()
        )

    def test_anonymous_get_redirected(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 302)

        self.assertIn(
            reverse("accounts:login"),
            response["Location"],
        )

    def test_anonymous_post_redirected(self):
        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(response.status_code, 302)

        self.assert_user_not_created()

    def test_admin_role_choices(self):
        self.client.force_login(self.admin)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        choices = {
            value
            for value, label in
            response.context["form"].fields["role"].choices
            if value
        }

        self.assertEqual(
            choices,
            {"Editor", "Viewer"},
        )

    def test_superuser_role_choices(self):
        self.client.force_login(self.superuser)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        choices = {
            value
            for value, label in
            response.context["form"].fields["role"].choices
            if value
        }

        self.assertEqual(
            choices,
            {"Admin", "Editor", "Viewer"},
        )

    def test_editor_access_denied(self):
        self.client.force_login(self.editor)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(response.status_code, 403)

        self.assert_user_not_created()

    def test_viewer_access_denied(self):
        self.client.force_login(self.viewer)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(response.status_code, 403)

        self.assert_user_not_created()

    def test_no_role_access_denied(self):
        self.client.force_login(self.no_role)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

    def test_admin_can_create_editor(self):
        self.client.force_login(self.admin)

        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertRedirects(
            response,
            self.settings_url,
            fetch_redirect_response=False,
        )

        user = User.objects.get(
            username=self.payload["username"]
        )

        self.assertCountEqual(
            user.groups.values_list("name", flat=True),
            ["Editor"],
        )

        self.assertTrue(user.is_active)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_admin_can_create_viewer(self):
        self.client.force_login(self.admin)

        self.payload["role"] = "Viewer"

        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(response.status_code, 302)

        user = User.objects.get(
            username=self.payload["username"]
        )

        self.assertCountEqual(
            user.groups.values_list("name", flat=True),
            ["Viewer"],
        )

    def test_superuser_can_create_admin(self):
        self.client.force_login(self.superuser)

        self.payload["role"] = "Admin"

        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(response.status_code, 302)

        user = User.objects.get(
            username=self.payload["username"]
        )

        self.assertCountEqual(
            user.groups.values_list("name", flat=True),
            ["Admin"],
        )

        self.assertFalse(user.is_superuser)
        self.assertFalse(user.is_staff)

    def test_admin_cannot_create_admin(self):
        self.client.force_login(self.admin)

        self.payload["role"] = "Admin"

        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(response.status_code, 200)

        self.assertIn(
            "role",
            response.context["form"].errors,
        )

        self.assert_user_not_created()

    def test_forged_privilege_fields_ignored(self):
        self.client.force_login(self.admin)

        self.payload.update(
            {
                "is_superuser": "on",
                "is_staff": "on",
                "groups": [self.admin_group.pk],
            }
        )

        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(response.status_code, 302)

        user = User.objects.get(
            username=self.payload["username"]
        )

        self.assertFalse(user.is_superuser)
        self.assertFalse(user.is_staff)

        self.assertCountEqual(
            user.groups.values_list("name", flat=True),
            ["Editor"],
        )

    def test_password_hashing_and_authentication(self):
        self.client.force_login(self.admin)

        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(response.status_code, 302)

        user = User.objects.get(
            username=self.payload["username"]
        )

        self.assertNotEqual(
            user.password,
            self.payload["password1"],
        )

        self.assertTrue(
            user.check_password(
                self.payload["password1"]
            )
        )

        authenticated = authenticate(
            username=user.username,
            password=self.payload["password1"],
        )

        self.assertEqual(authenticated, user)

    def test_inactive_account_cannot_login(self):
        self.client.force_login(self.admin)

        self.payload.pop("is_active")

        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(response.status_code, 302)

        user = User.objects.get(
            username=self.payload["username"]
        )

        self.assertFalse(user.is_active)

        authenticated = authenticate(
            username=user.username,
            password=self.payload["password1"],
        )

        self.assertIsNone(authenticated)

    def test_duplicate_username_rejected(self):
        self.client.force_login(self.admin)

        self.payload["username"] = self.editor.username

        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(response.status_code, 200)

        self.assertIn(
            "username",
            response.context["form"].errors,
        )

        self.assertEqual(
            User.objects.filter(
                username=self.editor.username
            ).count(),
            1,
        )

    def test_weak_password_rejected(self):
        self.client.force_login(self.admin)

        self.payload["password1"] = "123"
        self.payload["password2"] = "123"

        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(response.status_code, 200)

        self.assertTrue(
            response.context["form"].errors
        )

        self.assert_user_not_created()

    def test_password_mismatch_rejected(self):
        self.client.force_login(self.admin)

        self.payload["password2"] = "DifferentPassword!"

        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(response.status_code, 200)

        self.assertIn(
            "password2",
            response.context["form"].errors,
        )

        self.assert_user_not_created()

    def test_invalid_email_rejected(self):
        self.client.force_login(self.admin)

        self.payload["email"] = "invalid-email"

        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(response.status_code, 200)

        self.assertIn(
            "email",
            response.context["form"].errors,
        )

        self.assert_user_not_created()

    def test_missing_role_rejected(self):
        self.client.force_login(self.admin)

        self.payload["role"] = ""

        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(response.status_code, 200)

        self.assertIn(
            "role",
            response.context["form"].errors,
        )

        self.assert_user_not_created()

    def test_missing_csrf_rejected(self):
        client = Client(
            enforce_csrf_checks=True
        )

        client.force_login(self.admin)

        response = client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(response.status_code, 403)

        self.assert_user_not_created()

    def test_ajax_success_with_valid_csrf(self):
        client = Client(
            enforce_csrf_checks=True
        )

        client.force_login(self.admin)

        response = client.get(
            self.url,
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        self.assertEqual(response.status_code, 200)

        token = client.cookies["csrftoken"].value

        response = client.post(
            self.url,
            self.payload,
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
            HTTP_X_CSRFTOKEN=token,
        )

        self.assertEqual(response.status_code, 204)

        self.assertEqual(response.content, b"")

        self.assertTrue(
            User.objects.filter(
                username=self.payload["username"]
            ).exists()
        )

    def test_ajax_form_fragment(self):
        self.client.force_login(self.admin)

        response = self.client.get(
            self.url,
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        self.assertEqual(response.status_code, 200)

        self.assertTemplateUsed(
            response,
            "accounts/user_create_fields.html",
        )

        self.assertContains(
            response,
            "um-user-form",
        )

        self.assertNotContains(
            response,
            "<html",
        )

        self.assertIn(
            "no-store",
            response["Cache-Control"],
        )

    def test_ajax_validation_error(self):
        self.client.force_login(self.admin)

        self.payload["role"] = "Admin"

        response = self.client.post(
            self.url,
            self.payload,
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        self.assertEqual(response.status_code, 422)

        self.assertTemplateUsed(
            response,
            "accounts/user_create_fields.html",
        )

        self.assertIn(
            "role",
            response.context["form"].errors,
        )

        self.assert_user_not_created()

    def test_atomic_transaction_rollback(self):
        self.client.force_login(self.admin)

        manager_class = type(self.admin.groups)

        with patch.object(
            manager_class,
            "set",
            side_effect=IntegrityError(
                "Simulated role assignment failure"
            ),
        ):
            response = self.client.post(
                self.url,
                self.payload,
            )

        self.assertEqual(response.status_code, 200)

        self.assertTrue(
            response.context["form"].non_field_errors()
        )

        self.assert_user_not_created()

    def test_unsupported_http_method(self):
        self.client.force_login(self.admin)

        response = self.client.put(self.url)

        self.assertEqual(response.status_code, 405)

        self.assert_user_not_created()
