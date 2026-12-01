
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.models import Group
from django.test import Client, TestCase
from django.urls import reverse


User = get_user_model()


class ResetPasswordTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        admin_group, _ = Group.objects.get_or_create(
            name="Admin"
        )

        editor_group, _ = Group.objects.get_or_create(
            name="Editor"
        )

        viewer_group, _ = Group.objects.get_or_create(
            name="Viewer"
        )

        cls.old_password = "Violet!Cedar92#Orbit"
        cls.new_password = "Quartz!Maple83#River"

        cls.superuser = User.objects.create_superuser(
            username="reset_superuser",
            password=cls.old_password,
        )

        cls.admin = User.objects.create_user(
            username="reset_admin",
            password=cls.old_password,
        )

        cls.other_admin = User.objects.create_user(
            username="reset_other_admin",
            password=cls.old_password,
        )

        cls.editor = User.objects.create_user(
            username="reset_editor",
            first_name="Original",
            last_name="Editor",
            email="editor@example.com",
            password=cls.old_password,
        )

        cls.viewer = User.objects.create_user(
            username="reset_viewer",
            password=cls.old_password,
        )

        cls.staff = User.objects.create_user(
            username="reset_staff",
            password=cls.old_password,
            is_staff=True,
        )

        cls.no_role = User.objects.create_user(
            username="reset_no_role",
        )

        cls.admin.groups.add(admin_group)
        cls.other_admin.groups.add(admin_group)
        cls.editor.groups.add(editor_group)
        cls.viewer.groups.add(viewer_group)
        cls.staff.groups.add(viewer_group)

    def setUp(self):
        self.url = self.reset_url(self.editor)

        self.payload = {
            "new_password1": self.new_password,
            "new_password2": self.new_password,
        }

    def reset_url(self, user):
        return reverse(
            "core:user-reset-password",
            args=[user.pk],
        )

    def assert_old_password_preserved(self, user):
        user.refresh_from_db()

        self.assertTrue(
            user.check_password(self.old_password)
        )

        self.assertFalse(
            user.check_password(self.new_password)
        )

    def test_anonymous_access_rejected(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 302)

        self.assertIn(
            reverse("accounts:login"),
            response["Location"],
        )

        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(response.status_code, 302)

        self.assert_old_password_preserved(
            self.editor
        )

    def test_non_admin_access_denied(self):
        for actor in (
            self.editor,
            self.viewer,
            self.no_role,
        ):
            with self.subTest(actor=actor.username):
                self.client.force_login(actor)

                self.assertEqual(
                    self.client.get(self.url).status_code,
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

        self.assert_old_password_preserved(
            self.editor
        )

    def test_protected_accounts_cannot_be_reset(self):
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
                    url = self.reset_url(target)

                    self.assertEqual(
                        self.client.get(url).status_code,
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

                    self.assert_old_password_preserved(
                        target
                    )

    def test_admin_cannot_reset_other_admin(self):
        self.client.force_login(self.admin)

        url = self.reset_url(self.other_admin)

        self.assertEqual(
            self.client.get(url).status_code,
            403,
        )

        response = self.client.post(
            url,
            self.payload,
        )

        self.assertEqual(response.status_code, 403)

        self.assert_old_password_preserved(
            self.other_admin
        )

    def test_missing_user_returns_404(self):
        self.client.force_login(self.admin)

        url = reverse(
            "core:user-reset-password",
            args=[0],
        )

        self.assertEqual(
            self.client.get(url).status_code,
            404,
        )

        response = self.client.post(
            url,
            self.payload,
        )

        self.assertEqual(response.status_code, 404)

    def test_get_does_not_change_password(self):
        self.client.force_login(self.admin)

        original_hash = self.editor.password

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        self.assertTemplateUsed(
            response,
            "accounts/user_reset_password.html",
        )

        self.assertNotContains(
            response,
            self.old_password,
        )

        self.assertNotContains(
            response,
            original_hash,
        )

        self.editor.refresh_from_db()

        self.assertEqual(
            self.editor.password,
            original_hash,
        )

    def test_superuser_can_reset_regular_admin(self):
        self.client.force_login(self.superuser)

        response = self.client.post(
            self.reset_url(self.other_admin),
            self.payload,
        )

        self.assertEqual(response.status_code, 302)

        self.other_admin.refresh_from_db()

        self.assertTrue(
            self.other_admin.check_password(
                self.new_password
            )
        )

        self.assertCountEqual(
            self.other_admin.groups.values_list(
                "name",
                flat=True,
            ),
            ["Admin"],
        )

        self.assertFalse(
            self.other_admin.is_superuser
        )

    def test_admin_can_reset_editor_and_viewer(self):
        self.client.force_login(self.admin)

        for target in (self.editor, self.viewer):
            with self.subTest(
                target=target.username
            ):
                response = self.client.post(
                    self.reset_url(target),
                    self.payload,
                )

                self.assertRedirects(
                    response,
                    reverse("core:settings"),
                    fetch_redirect_response=False,
                )

                target.refresh_from_db()

                self.assertTrue(
                    target.check_password(
                        self.new_password
                    )
                )

                self.assertNotEqual(
                    target.password,
                    self.new_password,
                )

    def test_old_password_rejected_and_new_password_accepted(self):
        self.client.force_login(self.admin)

        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(response.status_code, 302)

        old_authentication = authenticate(
            username=self.editor.username,
            password=self.old_password,
        )

        new_authentication = authenticate(
            username=self.editor.username,
            password=self.new_password,
        )

        self.assertIsNone(old_authentication)

        self.assertEqual(
            new_authentication,
            self.editor,
        )

    def test_weak_password_rejected(self):
        self.client.force_login(self.admin)

        response = self.client.post(
            self.url,
            {
                "new_password1": "123",
                "new_password2": "123",
            },
        )

        self.assertEqual(response.status_code, 200)

        self.assertTrue(
            response.context["form"].errors
        )

        self.assert_old_password_preserved(
            self.editor
        )

    def test_password_mismatch_rejected(self):
        self.client.force_login(self.admin)

        response = self.client.post(
            self.url,
            {
                "new_password1": self.new_password,
                "new_password2": self.old_password,
            },
        )

        self.assertEqual(response.status_code, 200)

        self.assertTrue(
            response.context["form"].errors
        )

        self.assert_old_password_preserved(
            self.editor
        )

    def test_empty_password_rejected(self):
        self.client.force_login(self.admin)

        response = self.client.post(
            self.url,
            {
                "new_password1": "",
                "new_password2": "",
            },
        )

        self.assertEqual(response.status_code, 200)

        self.assertTrue(
            response.context["form"].errors
        )

        self.assert_old_password_preserved(
            self.editor
        )

    def test_forged_account_fields_ignored(self):
        self.client.force_login(self.admin)

        self.payload.update(
            {
                "username": "forged_username",
                "email": "forged@example.com",
                "first_name": "Forged",
                "last_name": "Account",
                "role": "Admin",
                "is_staff": "on",
                "is_superuser": "on",
                "is_active": "false",
                "user_id": self.superuser.pk,
                "groups": [
                    Group.objects.get(
                        name="Admin"
                    ).pk
                ],
            }
        )

        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(response.status_code, 302)

        self.editor.refresh_from_db()

        self.assertEqual(
            self.editor.username,
            "reset_editor",
        )

        self.assertEqual(
            self.editor.email,
            "editor@example.com",
        )

        self.assertEqual(
            self.editor.first_name,
            "Original",
        )

        self.assertEqual(
            self.editor.last_name,
            "Editor",
        )

        self.assertTrue(self.editor.is_active)
        self.assertFalse(self.editor.is_staff)
        self.assertFalse(self.editor.is_superuser)

        self.assertCountEqual(
            self.editor.groups.values_list(
                "name",
                flat=True,
            ),
            ["Editor"],
        )

        self.assertTrue(
            self.editor.check_password(
                self.new_password
            )
        )

        self.assert_old_password_preserved(
            self.superuser
        )

    def test_inactive_account_remains_inactive(self):
        self.editor.is_active = False

        self.editor.save(
            update_fields=["is_active"]
        )

        self.client.force_login(self.admin)

        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(response.status_code, 302)

        self.editor.refresh_from_db()

        self.assertFalse(self.editor.is_active)

        self.assertTrue(
            self.editor.check_password(
                self.new_password
            )
        )

        authenticated = authenticate(
            username=self.editor.username,
            password=self.new_password,
        )

        self.assertIsNone(authenticated)

    def test_csrf_protection(self):
        client = Client(
            enforce_csrf_checks=True
        )

        client.force_login(self.admin)

        response = client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(response.status_code, 403)

        response = client.post(
            self.url,
            self.payload,
            HTTP_X_CSRFTOKEN="invalid-token",
        )

        self.assertEqual(response.status_code, 403)

        self.assert_old_password_preserved(
            self.editor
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
            "accounts/user_reset_password_fields.html",
        )

        self.assertContains(
            response,
            "Reset Password",
        )

        self.assertContains(
            response,
            self.editor.username,
        )

        self.assertNotContains(response, "<html")

        self.assertNotContains(
            response,
            self.editor.password,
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

        self.editor.refresh_from_db()

        self.assertTrue(
            self.editor.check_password(
                self.new_password
            )
        )

    def test_ajax_validation_error_does_not_echo_password(self):
        self.client.force_login(self.admin)

        response = self.client.post(
            self.url,
            {
                "new_password1": self.new_password,
                "new_password2": self.old_password,
            },
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        self.assertEqual(response.status_code, 422)

        self.assertTemplateUsed(
            response,
            "accounts/user_reset_password_fields.html",
        )

        self.assertTrue(
            response.context["form"].errors
        )

        self.assertNotContains(
            response,
            self.new_password,
            status_code=422,
        )

        self.assertNotContains(
            response,
            self.old_password,
            status_code=422,
        )

        self.assert_old_password_preserved(
            self.editor
        )

    def test_existing_session_invalidated_after_reset(self):
        user_client = Client()

        user_client.force_login(self.editor)

        overview_url = reverse("core:overview")

        response = user_client.get(overview_url)

        self.assertEqual(response.status_code, 200)

        self.client.force_login(self.admin)

        response = self.client.post(
            self.url,
            self.payload,
        )

        self.assertEqual(response.status_code, 302)

        response = user_client.get(overview_url)

        self.assertEqual(response.status_code, 302)

        self.assertIn(
            reverse("accounts:login"),
            response["Location"],
        )

        self.assertTrue(
            user_client.login(
                username=self.editor.username,
                password=self.new_password,
            )
        )

        response = user_client.get(overview_url)

        self.assertEqual(response.status_code, 200)

    def test_unsupported_http_methods(self):
        self.client.force_login(self.admin)

        self.assertEqual(
            self.client.put(self.url).status_code,
            405,
        )

        self.assertEqual(
            self.client.delete(self.url).status_code,
            405,
        )

        self.assert_old_password_preserved(
            self.editor
        )

    def test_reset_action_visibility(self):
        self.client.force_login(self.admin)

        response = self.client.get(
            reverse("core:settings")
        )

        self.assertEqual(response.status_code, 200)

        self.assertContains(
            response,
            self.reset_url(self.editor),
        )

        self.assertContains(
            response,
            self.reset_url(self.viewer),
        )

        for target in (
            self.admin,
            self.other_admin,
            self.superuser,
            self.staff,
        ):
            with self.subTest(
                target=target.username
            ):
                self.assertNotContains(
                    response,
                    self.reset_url(target),
                )
