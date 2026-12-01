
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.base_user import AbstractBaseUser
from django.db import IntegrityError
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from apps.core.models import AuditLog


User = get_user_model()


class SessionRevocationTests(TestCase):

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
        cls.new_password = "Quartz!Maple83#River"

        cls.admin = User.objects.create_user(
            username="session_admin",
            password=cls.password,
        )

        cls.editor = User.objects.create_user(
            username="session_editor",
            password=cls.password,
        )

        cls.viewer = User.objects.create_user(
            username="session_viewer",
            password=cls.password,
        )

        cls.admin.groups.add(admin_group)
        cls.editor.groups.add(editor_group)
        cls.viewer.groups.add(viewer_group)

    def setUp(self):
        self.client.force_login(self.admin)

        self.overview_url = reverse("core:overview")

        self.deactivate_url = reverse(
            "core:user-status",
            args=[self.editor.pk, "deactivate"],
        )

        self.activate_url = reverse(
            "core:user-status",
            args=[self.editor.pk, "activate"],
        )

    def login_editor(self):
        client = Client()

        self.assertTrue(
            client.login(
                username=self.editor.username,
                password=self.password,
            )
        )

        return client

    def assert_session_denied(self, client):
        response = client.get(self.overview_url)

        self.assertEqual(response.status_code, 302)

        self.assertIn(
            reverse("accounts:login"),
            response["Location"],
        )

    def change_status(self, url):
        response = self.client.post(url)

        self.assertEqual(response.status_code, 302)

        self.editor.refresh_from_db()

    def test_legacy_session_hash_preserved(self):
        self.assertEqual(
            self.editor.session_version,
            0,
        )

        self.assertEqual(
            self.editor.get_session_auth_hash(),
            AbstractBaseUser.get_session_auth_hash(
                self.editor
            ),
        )

        editor_client = self.login_editor()

        self.assertEqual(
            editor_client.get(
                self.overview_url
            ).status_code,
            200,
        )

    def test_old_session_cannot_return_after_reactivation(self):
        editor_client = self.login_editor()

        self.change_status(self.deactivate_url)
        self.change_status(self.activate_url)

        self.assertTrue(self.editor.is_active)

        self.assert_session_denied(editor_client)

    def test_multiple_sessions_revoked_without_affecting_other_users(self):
        first_client = self.login_editor()
        second_client = self.login_editor()

        viewer_client = Client()

        self.assertTrue(
            viewer_client.login(
                username=self.viewer.username,
                password=self.password,
            )
        )

        self.change_status(self.deactivate_url)
        self.change_status(self.activate_url)

        self.assert_session_denied(first_client)
        self.assert_session_denied(second_client)

        self.assertEqual(
            viewer_client.get(
                self.overview_url
            ).status_code,
            200,
        )

        self.assertEqual(
            self.client.get(
                self.overview_url
            ).status_code,
            200,
        )

    def test_inactive_session_denied_and_remains_revoked(self):
        editor_client = self.login_editor()

        self.change_status(self.deactivate_url)

        self.assertFalse(self.editor.is_active)

        self.assert_session_denied(editor_client)

        self.change_status(self.activate_url)

        self.assert_session_denied(editor_client)

    def test_fresh_login_after_reactivation_preserves_password(self):
        original_password = self.editor.password

        self.change_status(self.deactivate_url)

        editor_client = Client()

        self.assertFalse(
            editor_client.login(
                username=self.editor.username,
                password=self.password,
            )
        )

        self.change_status(self.activate_url)

        self.assertTrue(
            editor_client.login(
                username=self.editor.username,
                password=self.password,
            )
        )

        self.assertEqual(
            editor_client.get(
                self.overview_url
            ).status_code,
            200,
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

    def test_session_version_changes_only_on_actual_status_change(self):
        initial_version = self.editor.session_version

        self.change_status(self.deactivate_url)

        self.assertEqual(
            self.editor.session_version,
            initial_version + 1,
        )

        self.change_status(self.deactivate_url)

        self.assertEqual(
            self.editor.session_version,
            initial_version + 1,
        )

        self.change_status(self.activate_url)

        self.assertEqual(
            self.editor.session_version,
            initial_version + 2,
        )

        self.change_status(self.activate_url)

        self.assertEqual(
            self.editor.session_version,
            initial_version + 2,
        )

        self.assertEqual(
            AuditLog.objects.count(),
            2,
        )

    def test_failed_audit_preserves_status_version_and_session(self):
        editor_client = self.login_editor()

        initial_version = self.editor.session_version

        with patch(
            "apps.accounts.user_status_views.record_user_event",
            side_effect=IntegrityError(
                "Simulated audit failure"
            ),
        ):
            with self.assertRaises(IntegrityError):
                self.client.post(
                    self.deactivate_url
                )

        self.editor.refresh_from_db()

        self.assertTrue(self.editor.is_active)

        self.assertEqual(
            self.editor.session_version,
            initial_version,
        )

        self.assertFalse(
            AuditLog.objects.exists()
        )

        self.assertEqual(
            editor_client.get(
                self.overview_url
            ).status_code,
            200,
        )

    def test_password_reset_revokes_versioned_session(self):
        self.change_status(self.deactivate_url)
        self.change_status(self.activate_url)

        editor_client = self.login_editor()

        reset_url = reverse(
            "core:user-reset-password",
            args=[self.editor.pk],
        )

        response = self.client.post(
            reset_url,
            {
                "new_password1": self.new_password,
                "new_password2": self.new_password,
            },
        )

        self.assertEqual(response.status_code, 302)

        self.assert_session_denied(editor_client)

        self.assertFalse(
            editor_client.login(
                username=self.editor.username,
                password=self.password,
            )
        )

        self.assertTrue(
            editor_client.login(
                username=self.editor.username,
                password=self.new_password,
            )
        )

    def test_fallback_secret_respects_session_version(self):
        old_secret = "test-only-old-secret-key"
        new_secret = "test-only-new-secret-key"

        self.editor.session_version = 1

        with override_settings(
            SECRET_KEY=old_secret,
            SECRET_KEY_FALLBACKS=[],
        ):
            previous_hash = (
                self.editor.get_session_auth_hash()
            )

        with override_settings(
            SECRET_KEY=new_secret,
            SECRET_KEY_FALLBACKS=[old_secret],
        ):
            self.assertIn(
                previous_hash,
                list(
                    self.editor.get_session_auth_fallback_hash()
                ),
            )

            self.editor.session_version = 2

            self.assertNotIn(
                previous_hash,
                list(
                    self.editor.get_session_auth_fallback_hash()
                ),
            )

            self.assertNotEqual(
                previous_hash,
                self.editor.get_session_auth_hash(),
            )
