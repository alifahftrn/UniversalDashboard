
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import IntegrityError
from django.test import Client, TestCase
from django.urls import reverse


User = get_user_model()


class EditUserTests(TestCase):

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
            username="edit_test_superuser",
            password="Super!Cedar92#Orbit",
        )

        cls.admin = User.objects.create_user(
            username="edit_test_admin",
        )

        cls.other_admin = User.objects.create_user(
            username="edit_test_other_admin",
        )

        cls.editor = User.objects.create_user(
            username="edit_test_editor",
            first_name="Original",
            last_name="Editor",
            email="original@example.com",
            password="Editor!Cedar92#Orbit",
        )

        cls.viewer = User.objects.create_user(
            username="edit_test_viewer",
        )

        cls.staff = User.objects.create_user(
            username="edit_test_staff",
            is_staff=True,
        )

        cls.no_role = User.objects.create_user(
            username="edit_test_no_role",
        )

        cls.admin.groups.add(cls.admin_group)
        cls.other_admin.groups.add(cls.admin_group)
        cls.editor.groups.add(cls.editor_group)
        cls.viewer.groups.add(cls.viewer_group)
        cls.staff.groups.add(cls.viewer_group)

    def setUp(self):
        self.url = self.edit_url(self.editor)

        self.settings_url = reverse(
            "core:settings"
        )

        self.payload = {
            "first_name": "Updated",
            "last_name": "Account",
            "email": "updated@example.com",
            "role": "Viewer",
        }

    def edit_url(self, user):
        return reverse(
            "core:user-edit",
            args=[user.pk],
        )

    def assert_editor_unchanged(self):
        self.editor.refresh_from_db()

        self.assertEqual(
            self.editor.first_name,
            "Original",
        )

        self.assertEqual(
            self.editor.last_name,
            "Editor",
        )

        self.assertEqual(
            self.editor.email,
            "original@example.com",
        )

        self.assertCountEqual(
            self.editor.groups.values_list(
                "name",
                flat=True,
            ),
            ["Editor"],
        )

    def test_anonymous_access_redirected(self):
        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            302,
        )

        self.assertIn(
            reverse("accounts:login"),
            response["Location"],
        )

        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(
            response.status_code,
            302,
        )

        self.assert_editor_unchanged()

    def test_non_admin_access_denied(self):
        for actor in (
            self.editor,
            self.viewer,
            self.no_role,
        ):
            with self.subTest(actor=actor.username):
                self.client.force_login(actor)

                response = self.client.get(self.url)

                self.assertEqual(
                    response.status_code,
                    403,
                )

                response = self.client.post(
                    self.url,
                    self.payload,
                )

                self.assertEqual(
                    response.status_code,
                    403,
                )

        self.assert_editor_unchanged()

    def test_admin_form_initial_values(self):
        self.client.force_login(self.admin)

        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            200,
        )

        form = response.context["form"]

        self.assertEqual(
            form.initial["first_name"],
            "Original",
        )

        self.assertEqual(
            form.initial["last_name"],
            "Editor",
        )

        self.assertEqual(
            form.initial["email"],
            "original@example.com",
        )

        self.assertEqual(
            form.initial["role"],
            "Editor",
        )

        choices = {
            value
            for value, label in
            form.fields["role"].choices
            if value
        }

        self.assertEqual(
            choices,
            {"Editor", "Viewer"},
        )

    def test_superuser_role_choices(self):
        self.client.force_login(self.superuser)

        response = self.client.get(self.url)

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

    def test_admin_cannot_edit_other_admin(self):
        self.client.force_login(self.admin)

        url = self.edit_url(
            self.other_admin
        )

        response = self.client.get(url)

        self.assertEqual(
            response.status_code,
            403,
        )

        response = self.client.post(
            url,
            self.payload,
        )

        self.assertEqual(
            response.status_code,
            403,
        )

        self.assertCountEqual(
            self.other_admin.groups.values_list(
                "name",
                flat=True,
            ),
            ["Admin"],
        )

    def test_protected_accounts_cannot_be_edited(self):
        for actor in (
            self.admin,
            self.superuser,
        ):
            self.client.force_login(actor)

            for target in (
                actor,
                self.superuser,
                self.staff,
            ):
                with self.subTest(
                    actor=actor.username,
                    target=target.username,
                ):
                    url = self.edit_url(target)

                    response = self.client.get(url)

                    self.assertEqual(
                        response.status_code,
                        403,
                    )

                    response = self.client.post(
                        url,
                        self.payload,
                    )

                    self.assertEqual(
                        response.status_code,
                        403,
                    )

    def test_missing_user_returns_404(self):
        self.client.force_login(self.admin)

        url = reverse(
            "core:user-edit",
            args=[0],
        )

        response = self.client.get(url)

        self.assertEqual(
            response.status_code,
            404,
        )

        response = self.client.post(
            url,
            self.payload,
        )

        self.assertEqual(
            response.status_code,
            404,
        )

    def test_admin_can_update_profile_and_role(self):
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

        self.editor.refresh_from_db()

        self.assertEqual(
            self.editor.first_name,
            "Updated",
        )

        self.assertEqual(
            self.editor.last_name,
            "Account",
        )

        self.assertEqual(
            self.editor.email,
            "updated@example.com",
        )

        self.assertCountEqual(
            self.editor.groups.values_list(
                "name",
                flat=True,
            ),
            ["Viewer"],
        )

    def test_superuser_can_promote_user_to_admin(self):
        self.client.force_login(self.superuser)

        self.payload["role"] = "Admin"

        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(
            response.status_code,
            302,
        )

        self.editor.refresh_from_db()

        self.assertCountEqual(
            self.editor.groups.values_list(
                "name",
                flat=True,
            ),
            ["Admin"],
        )

        self.assertFalse(
            self.editor.is_superuser
        )

        self.assertFalse(
            self.editor.is_staff
        )

    def test_superuser_can_edit_existing_admin(self):
        self.client.force_login(self.superuser)

        self.payload["role"] = "Editor"

        response = self.client.post(
            self.edit_url(self.other_admin),
            self.payload,
        )

        self.assertEqual(
            response.status_code,
            302,
        )

        self.other_admin.refresh_from_db()

        self.assertCountEqual(
            self.other_admin.groups.values_list(
                "name",
                flat=True,
            ),
            ["Editor"],
        )

    def test_admin_cannot_assign_admin_role(self):
        self.client.force_login(self.admin)

        self.payload["role"] = "Admin"

        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertIn(
            "role",
            response.context["form"].errors,
        )

        self.assert_editor_unchanged()

    def test_forged_sensitive_fields_ignored(self):
        self.client.force_login(self.admin)

        original_password = self.editor.password
        original_username = self.editor.username

        self.payload.update(
            {
                "username": "forged_username",
                "password": "forged_password",
                "is_superuser": "on",
                "is_staff": "on",
                "is_active": "false",
                "groups": [self.admin_group.pk],
            }
        )

        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(
            response.status_code,
            302,
        )

        self.editor.refresh_from_db()

        self.assertEqual(
            self.editor.username,
            original_username,
        )

        self.assertEqual(
            self.editor.password,
            original_password,
        )

        self.assertTrue(
            self.editor.is_active
        )

        self.assertFalse(
            self.editor.is_staff
        )

        self.assertFalse(
            self.editor.is_superuser
        )

        self.assertCountEqual(
            self.editor.groups.values_list(
                "name",
                flat=True,
            ),
            ["Viewer"],
        )

    def test_invalid_email_rejected(self):
        self.client.force_login(self.admin)

        self.payload["email"] = "invalid-email"

        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertIn(
            "email",
            response.context["form"].errors,
        )

        self.assert_editor_unchanged()

    def test_invalid_or_missing_role_rejected(self):
        self.client.force_login(self.admin)

        for role in ("", "UnknownRole"):
            with self.subTest(role=role):
                self.payload["role"] = role

                response = self.client.post(
                    self.url,
                    self.payload,
                )

                self.assertEqual(
                    response.status_code,
                    200,
                )

                self.assertIn(
                    "role",
                    response.context["form"].errors,
                )

                self.assert_editor_unchanged()

    def test_non_role_groups_preserved(self):
        self.client.force_login(self.admin)

        extra_group = Group.objects.create(
            name="AdditionalTestPermission"
        )

        self.editor.groups.add(
            extra_group,
            self.viewer_group,
        )

        self.payload["email"] = (
            "UPDATED@EXAMPLE.COM"
        )

        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(
            response.status_code,
            302,
        )

        self.editor.refresh_from_db()

        self.assertEqual(
            self.editor.email,
            "updated@example.com",
        )

        self.assertCountEqual(
            self.editor.groups.values_list(
                "name",
                flat=True,
            ),
            [
                "Viewer",
                "AdditionalTestPermission",
            ],
        )

    def test_inactive_account_remains_inactive(self):
        self.editor.is_active = False

        self.editor.save(
            update_fields=["is_active"]
        )

        self.client.force_login(self.admin)

        self.payload["is_active"] = "on"

        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(
            response.status_code,
            302,
        )

        self.editor.refresh_from_db()

        self.assertFalse(
            self.editor.is_active
        )

    def test_csrf_protection(self):
        client = Client(
            enforce_csrf_checks=True
        )

        client.force_login(self.admin)

        response = client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(
            response.status_code,
            403,
        )

        response = client.post(
            self.url,
            self.payload,
            HTTP_X_CSRFTOKEN="invalid-token",
        )

        self.assertEqual(
            response.status_code,
            403,
        )

        self.assert_editor_unchanged()

    def test_ajax_form_fragment(self):
        self.client.force_login(self.admin)

        response = self.client.get(
            self.url,
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertTemplateUsed(
            response,
            "accounts/user_edit_fields.html",
        )

        self.assertContains(
            response,
            "Save Changes",
        )

        self.assertContains(
            response,
            self.editor.username,
        )

        self.assertNotContains(
            response,
            "<html",
        )

        self.assertIn(
            "no-store",
            response["Cache-Control"],
        )

    def test_ajax_success_with_valid_csrf(self):
        client = Client(
            enforce_csrf_checks=True
        )

        client.force_login(self.admin)

        response = client.get(
            self.url,
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        token = client.cookies[
            "csrftoken"
        ].value

        response = client.post(
            self.url,
            self.payload,
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
            HTTP_X_CSRFTOKEN=token,
        )

        self.assertEqual(
            response.status_code,
            204,
        )

        self.assertEqual(
            response.content,
            b"",
        )

        self.editor.refresh_from_db()

        self.assertEqual(
            self.editor.email,
            "updated@example.com",
        )

        self.assertCountEqual(
            self.editor.groups.values_list(
                "name",
                flat=True,
            ),
            ["Viewer"],
        )

    def test_ajax_validation_error(self):
        self.client.force_login(self.admin)

        self.payload["role"] = "Admin"

        response = self.client.post(
            self.url,
            self.payload,
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        self.assertEqual(
            response.status_code,
            422,
        )

        self.assertTemplateUsed(
            response,
            "accounts/user_edit_fields.html",
        )

        self.assertIn(
            "role",
            response.context["form"].errors,
        )

        self.assert_editor_unchanged()

    def test_atomic_transaction_rollback(self):
        self.client.force_login(self.admin)

        manager_class = type(
            self.editor.groups
        )

        with patch.object(
            manager_class,
            "add",
            side_effect=IntegrityError(
                "Simulated role assignment failure"
            ),
        ):
            response = self.client.post(
                self.url,
                self.payload,
            )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertTrue(
            response.context["form"].non_field_errors()
        )

        self.assert_editor_unchanged()

    def test_unavailable_role_rejected(self):
        self.client.force_login(self.admin)

        self.viewer_group.delete()

        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertIn(
            "role",
            response.context["form"].errors,
        )

        self.assert_editor_unchanged()

    def test_unsupported_http_method(self):
        self.client.force_login(self.admin)

        response = self.client.put(
            self.url
        )

        self.assertEqual(
            response.status_code,
            405,
        )

        self.assert_editor_unchanged()

    def test_user_list_edit_action_visibility(self):
        self.client.force_login(self.admin)

        response = self.client.get(
            self.settings_url
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertContains(
            response,
            self.edit_url(self.editor),
        )

        for protected_user in (
            self.admin,
            self.other_admin,
            self.superuser,
            self.staff,
        ):
            with self.subTest(
                user=protected_user.username
            ):
                self.assertNotContains(
                    response,
                    self.edit_url(protected_user),
                )