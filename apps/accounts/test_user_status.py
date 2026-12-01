
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.models import Group
from django.test import Client, TestCase
from django.urls import reverse


User = get_user_model()


class UserStatusTests(TestCase):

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

        cls.password = "Violet!Cedar92#Orbit"

        cls.superuser = User.objects.create_superuser(
            username="status_superuser",
            password=cls.password,
        )

        cls.admin = User.objects.create_user(
            username="status_admin",
        )

        cls.other_admin = User.objects.create_user(
            username="status_other_admin",
        )

        cls.editor = User.objects.create_user(
            username="status_editor",
            password=cls.password,
            email="editor@example.com",
        )

        cls.viewer = User.objects.create_user(
            username="status_viewer",
        )

        cls.staff = User.objects.create_user(
            username="status_staff",
            is_staff=True,
        )

        cls.admin.groups.add(admin_group)
        cls.other_admin.groups.add(admin_group)
        cls.editor.groups.add(editor_group)
        cls.viewer.groups.add(viewer_group)
        cls.staff.groups.add(viewer_group)

    def status_url(self, user, action="deactivate"):
        return reverse(
            "core:user-status",
            args=[user.pk, action],
        )

    def assert_active(self, user, expected):
        user.refresh_from_db()

        self.assertEqual(
            user.is_active,
            expected,
        )

    def test_anonymous_access_rejected(self):
        url = self.status_url(self.editor)

        self.assertEqual(
            self.client.get(url).status_code,
            302,
        )

        self.assertEqual(
            self.client.post(url).status_code,
            302,
        )

        self.assert_active(self.editor, True)

    def test_non_admin_access_denied(self):
        url = self.status_url(self.editor)

        for actor in (self.editor, self.viewer):
            with self.subTest(actor=actor.username):
                self.client.force_login(actor)

                self.assertEqual(
                    self.client.get(url).status_code,
                    403,
                )

                self.assertEqual(
                    self.client.post(url).status_code,
                    403,
                )

        self.assert_active(self.editor, True)

    def test_protected_accounts(self):
        for actor in (self.admin, self.superuser):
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
                    url = self.status_url(target)

                    self.assertEqual(
                        self.client.get(url).status_code,
                        403,
                    )

                    self.assertEqual(
                        self.client.post(url).status_code,
                        403,
                    )

                    self.assert_active(target, True)

    def test_admin_cannot_deactivate_other_admin(self):
        self.client.force_login(self.admin)

        url = self.status_url(self.other_admin)

        self.assertEqual(
            self.client.get(url).status_code,
            403,
        )

        self.assertEqual(
            self.client.post(url).status_code,
            403,
        )

        self.assert_active(self.other_admin, True)

    def test_superuser_can_manage_regular_admin(self):
        self.client.force_login(self.superuser)

        response = self.client.post(
            self.status_url(self.other_admin)
        )

        self.assertEqual(response.status_code, 302)
        self.assert_active(self.other_admin, False)

        response = self.client.post(
            self.status_url(
                self.other_admin,
                "activate",
            )
        )

        self.assertEqual(response.status_code, 302)
        self.assert_active(self.other_admin, True)

    def test_invalid_action_and_missing_user(self):
        self.client.force_login(self.admin)

        invalid_url = self.status_url(
            self.editor,
            "unknown",
        )

        missing_url = reverse(
            "core:user-status",
            args=[0, "deactivate"],
        )

        for url in (invalid_url, missing_url):
            with self.subTest(url=url):
                self.assertEqual(
                    self.client.get(url).status_code,
                    404,
                )

                self.assertEqual(
                    self.client.post(url).status_code,
                    404,
                )

        self.assert_active(self.editor, True)

    def test_get_does_not_change_status(self):
        self.client.force_login(self.admin)

        url = self.status_url(self.editor)

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)

        self.assertTemplateUsed(
            response,
            "accounts/user_status.html",
        )

        response = self.client.get(
            url,
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        self.assertEqual(response.status_code, 200)

        self.assertTemplateUsed(
            response,
            "accounts/user_status_fields.html",
        )

        self.assertContains(
            response,
            "Deactivate User",
        )

        self.assertNotContains(
            response,
            "<html",
        )

        self.assertIn(
            "no-store",
            response["Cache-Control"],
        )

        self.assert_active(self.editor, True)

    def test_deactivate_preserves_account_data(self):
        self.client.force_login(self.admin)

        original_password = self.editor.password

        response = self.client.post(
            self.status_url(self.editor)
        )

        self.assertRedirects(
            response,
            reverse("core:settings"),
            fetch_redirect_response=False,
        )

        self.assert_active(self.editor, False)

        self.assertEqual(
            self.editor.email,
            "editor@example.com",
        )

        self.assertEqual(
            self.editor.password,
            original_password,
        )

        self.assertCountEqual(
            self.editor.groups.values_list(
                "name",
                flat=True,
            ),
            ["Editor"],
        )

    def test_activate_inactive_user(self):
        self.editor.is_active = False

        self.editor.save(
            update_fields=["is_active"]
        )

        self.client.force_login(self.admin)

        response = self.client.post(
            self.status_url(
                self.editor,
                "activate",
            )
        )

        self.assertEqual(response.status_code, 302)
        self.assert_active(self.editor, True)

    def test_repeated_actions_are_idempotent(self):
        self.client.force_login(self.admin)

        for action, expected in (
            ("deactivate", False),
            ("activate", True),
        ):
            for _ in range(2):
                response = self.client.post(
                    self.status_url(
                        self.editor,
                        action,
                    )
                )

                self.assertEqual(
                    response.status_code,
                    302,
                )

                self.assert_active(
                    self.editor,
                    expected,
                )

    def test_forged_fields_ignored(self):
        self.client.force_login(self.admin)

        original_password = self.editor.password

        response = self.client.post(
            self.status_url(self.editor),
            {
                "is_active": "true",
                "is_staff": "on",
                "is_superuser": "on",
                "role": "Admin",
                "username": "forged_username",
                "password": "forged_password",
                "user_id": self.superuser.pk,
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assert_active(self.editor, False)
        self.assert_active(self.superuser, True)

        self.assertFalse(self.editor.is_staff)
        self.assertFalse(self.editor.is_superuser)

        self.assertEqual(
            self.editor.username,
            "status_editor",
        )

        self.assertEqual(
            self.editor.password,
            original_password,
        )

        self.assertCountEqual(
            self.editor.groups.values_list(
                "name",
                flat=True,
            ),
            ["Editor"],
        )

    def test_missing_csrf_rejected(self):
        client = Client(
            enforce_csrf_checks=True
        )

        client.force_login(self.admin)

        response = client.post(
            self.status_url(self.editor)
        )

        self.assertEqual(response.status_code, 403)
        self.assert_active(self.editor, True)

    def test_ajax_success_with_valid_csrf(self):
        client = Client(
            enforce_csrf_checks=True
        )

        client.force_login(self.admin)

        url = self.status_url(self.editor)

        response = client.get(
            url,
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        self.assertEqual(response.status_code, 200)

        token = client.cookies["csrftoken"].value

        response = client.post(
            url,
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
            HTTP_X_CSRFTOKEN=token,
        )

        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.content, b"")

        self.assert_active(self.editor, False)

    def test_login_disabled_and_restored(self):
        self.client.force_login(self.admin)

        self.client.post(
            self.status_url(self.editor)
        )

        authenticated = authenticate(
            username=self.editor.username,
            password=self.password,
        )

        self.assertIsNone(authenticated)

        self.client.post(
            self.status_url(
                self.editor,
                "activate",
            )
        )

        authenticated = authenticate(
            username=self.editor.username,
            password=self.password,
        )

        self.assertEqual(
            authenticated,
            self.editor,
        )

    def test_existing_session_denied_while_inactive(self):
        user_client = Client()

        user_client.force_login(self.editor)

        overview_url = reverse("core:overview")

        response = user_client.get(overview_url)

        self.assertEqual(response.status_code, 200)

        self.client.force_login(self.admin)

        self.client.post(
            self.status_url(self.editor)
        )

        response = user_client.get(overview_url)

        self.assertEqual(response.status_code, 302)

        self.assertIn(
            reverse("accounts:login"),
            response["Location"],
        )

    def test_unsupported_http_methods(self):
        self.client.force_login(self.admin)

        url = self.status_url(self.editor)

        self.assertEqual(
            self.client.put(url).status_code,
            405,
        )

        self.assertEqual(
            self.client.delete(url).status_code,
            405,
        )

        self.assert_active(self.editor, True)
