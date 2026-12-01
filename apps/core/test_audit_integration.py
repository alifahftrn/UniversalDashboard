
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse

from apps.core.audit_service import record_user_event
from apps.core.models import AuditLog


User = get_user_model()


class AuditIntegrationTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        admin_group, _ = Group.objects.get_or_create(
            name="Admin"
        )

        editor_group, _ = Group.objects.get_or_create(
            name="Editor"
        )

        Group.objects.get_or_create(name="Viewer")

        cls.old_password = "Violet!Cedar92#Orbit"
        cls.new_password = "Quartz!Maple83#River"

        cls.admin = User.objects.create_user(
            username="integration_admin",
            password=cls.old_password,
        )

        cls.editor = User.objects.create_user(
            username="integration_editor",
            first_name="Original",
            last_name="Editor",
            email="original@example.com",
            password=cls.old_password,
        )

        cls.other_admin = User.objects.create_user(
            username="integration_other_admin",
        )

        cls.admin.groups.add(admin_group)
        cls.editor.groups.add(editor_group)
        cls.other_admin.groups.add(admin_group)

    def setUp(self):
        self.client.force_login(self.admin)

        self.create_url = reverse(
            "core:user-create"
        )

        self.edit_url = reverse(
            "core:user-edit",
            args=[self.editor.pk],
        )

        self.reset_url = reverse(
            "core:user-reset-password",
            args=[self.editor.pk],
        )

        self.activate_url = reverse(
            "core:user-status",
            args=[self.editor.pk, "activate"],
        )

        self.deactivate_url = reverse(
            "core:user-status",
            args=[self.editor.pk, "deactivate"],
        )

        self.create_payload = {
            "username": "integration_new_user",
            "first_name": "New",
            "last_name": "User",
            "email": "new@example.com",
            "role": "Editor",
            "password1": self.new_password,
            "password2": self.new_password,
            "is_active": "on",
        }

        self.edit_payload = {
            "first_name": "Original",
            "last_name": "Editor",
            "email": "original@example.com",
            "role": "Editor",
        }

        self.reset_payload = {
            "new_password1": self.new_password,
            "new_password2": self.new_password,
        }

    def assert_event(self, action, target):
        event = AuditLog.objects.get(
            action=action,
            target_id=str(target.pk),
        )

        self.assertEqual(
            event.actor_id,
            str(self.admin.pk),
        )

        self.assertEqual(
            event.actor_username,
            self.admin.username,
        )

        self.assertEqual(
            event.target_username,
            target.username,
        )

        return event

    def test_create_user_recorded(self):
        response = self.client.post(
            self.create_url,
            self.create_payload,
        )

        self.assertEqual(response.status_code, 302)

        target = User.objects.get(
            username="integration_new_user"
        )

        self.assert_event(
            AuditLog.Action.CREATE_USER,
            target,
        )

        self.assertEqual(
            AuditLog.objects.count(),
            1,
        )

    def test_profile_update_recorded(self):
        self.edit_payload["first_name"] = "Updated"

        response = self.client.post(
            self.edit_url,
            self.edit_payload,
        )

        self.assertEqual(response.status_code, 302)

        self.editor.refresh_from_db()

        self.assertEqual(
            self.editor.first_name,
            "Updated",
        )

        self.assert_event(
            AuditLog.Action.UPDATE_USER,
            self.editor,
        )

        self.assertEqual(
            AuditLog.objects.count(),
            1,
        )

    def test_role_change_recorded(self):
        self.edit_payload["role"] = "Viewer"

        response = self.client.post(
            self.edit_url,
            self.edit_payload,
        )

        self.assertEqual(response.status_code, 302)

        event = self.assert_event(
            AuditLog.Action.CHANGE_ROLE,
            self.editor,
        )

        self.assertEqual(
            event.previous_role,
            "Editor",
        )

        self.assertEqual(
            event.new_role,
            "Viewer",
        )

        self.assertEqual(
            AuditLog.objects.count(),
            1,
        )

    def test_profile_and_role_changes_recorded(self):
        self.edit_payload["first_name"] = "Updated"
        self.edit_payload["role"] = "Viewer"

        response = self.client.post(
            self.edit_url,
            self.edit_payload,
        )

        self.assertEqual(response.status_code, 302)

        self.assert_event(
            AuditLog.Action.UPDATE_USER,
            self.editor,
        )

        self.assert_event(
            AuditLog.Action.CHANGE_ROLE,
            self.editor,
        )

        self.assertEqual(
            AuditLog.objects.count(),
            2,
        )

    def test_unchanged_profile_creates_no_log(self):
        response = self.client.post(
            self.edit_url,
            self.edit_payload,
        )

        self.assertEqual(response.status_code, 302)

        self.assertFalse(
            AuditLog.objects.exists()
        )

    def test_status_changes_and_duplicate_requests(self):
        for _ in range(2):
            response = self.client.post(
                self.deactivate_url
            )

            self.assertEqual(
                response.status_code,
                302,
            )

        self.editor.refresh_from_db()

        self.assertFalse(self.editor.is_active)

        self.assert_event(
            AuditLog.Action.DEACTIVATE_USER,
            self.editor,
        )

        for _ in range(2):
            response = self.client.post(
                self.activate_url
            )

            self.assertEqual(
                response.status_code,
                302,
            )

        self.editor.refresh_from_db()

        self.assertTrue(self.editor.is_active)

        self.assert_event(
            AuditLog.Action.ACTIVATE_USER,
            self.editor,
        )

        self.assertEqual(
            AuditLog.objects.count(),
            2,
        )

    def test_password_reset_recorded_without_secrets(self):
        original_hash = self.editor.password

        response = self.client.post(
            self.reset_url,
            self.reset_payload,
        )

        self.assertEqual(response.status_code, 302)

        self.editor.refresh_from_db()

        self.assertTrue(
            self.editor.check_password(
                self.new_password
            )
        )

        self.assert_event(
            AuditLog.Action.RESET_PASSWORD,
            self.editor,
        )

        stored_logs = str(
            list(AuditLog.objects.values())
        )

        for secret in (
            self.old_password,
            self.new_password,
            original_hash,
            self.editor.password,
        ):
            self.assertNotIn(
                secret,
                stored_logs,
            )

        self.assertEqual(
            AuditLog.objects.count(),
            1,
        )

    def test_get_requests_create_no_logs(self):
        for url in (
            self.create_url,
            self.edit_url,
            self.activate_url,
            self.deactivate_url,
            self.reset_url,
        ):
            with self.subTest(url=url):
                response = self.client.get(url)

                self.assertEqual(
                    response.status_code,
                    200,
                )

        self.assertFalse(
            AuditLog.objects.exists()
        )

    def test_invalid_requests_create_no_logs(self):
        invalid_create = {
            **self.create_payload,
            "role": "Admin",
        }

        invalid_edit = {
            **self.edit_payload,
            "role": "Admin",
        }

        invalid_reset = {
            "new_password1": self.new_password,
            "new_password2": self.old_password,
        }

        for url, payload in (
            (self.create_url, invalid_create),
            (self.edit_url, invalid_edit),
            (self.reset_url, invalid_reset),
        ):
            with self.subTest(url=url):
                response = self.client.post(
                    url,
                    payload,
                    HTTP_X_REQUESTED_WITH="XMLHttpRequest",
                )

                self.assertEqual(
                    response.status_code,
                    422,
                )

        self.assertFalse(
            AuditLog.objects.exists()
        )

        self.assertFalse(
            User.objects.filter(
                username="integration_new_user"
            ).exists()
        )

        self.editor.refresh_from_db()

        self.assertTrue(
            self.editor.check_password(
                self.old_password
            )
        )

        self.assertCountEqual(
            self.editor.groups.values_list(
                "name",
                flat=True,
            ),
            ["Editor"],
        )

    def test_forbidden_requests_create_no_logs(self):
        targets = (
            (
                reverse(
                    "core:user-edit",
                    args=[self.other_admin.pk],
                ),
                self.edit_payload,
            ),
            (
                reverse(
                    "core:user-status",
                    args=[
                        self.other_admin.pk,
                        "deactivate",
                    ],
                ),
                {},
            ),
            (
                reverse(
                    "core:user-reset-password",
                    args=[self.other_admin.pk],
                ),
                self.reset_payload,
            ),
        )

        for url, payload in targets:
            with self.subTest(url=url):
                response = self.client.post(
                    url,
                    payload,
                )

                self.assertEqual(
                    response.status_code,
                    403,
                )

        self.assertFalse(
            AuditLog.objects.exists()
        )

    def test_create_rolled_back_when_audit_fails(self):
        with patch(
            "apps.accounts.create_user_views.record_user_event",
            side_effect=IntegrityError(
                "Simulated audit failure"
            ),
        ):
            response = self.client.post(
                self.create_url,
                self.create_payload,
            )

        self.assertEqual(response.status_code, 200)

        self.assertTrue(
            response.context["form"].non_field_errors()
        )

        self.assertFalse(
            User.objects.filter(
                username="integration_new_user"
            ).exists()
        )

        self.assertFalse(
            AuditLog.objects.exists()
        )

    def test_edit_and_logs_rolled_back_on_second_audit_failure(self):
        self.edit_payload["first_name"] = "Updated"
        self.edit_payload["role"] = "Viewer"

        def simulate_audit_failure(**kwargs):
            if kwargs["action"] == AuditLog.Action.CHANGE_ROLE:
                raise IntegrityError(
                    "Simulated second audit failure"
                )

            return record_user_event(**kwargs)

        with patch(
            "apps.accounts.edit_user_views.record_user_event",
            side_effect=simulate_audit_failure,
        ) as mocked_audit:
            response = self.client.post(
                self.edit_url,
                self.edit_payload,
            )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            mocked_audit.call_count,
            2,
        )

        self.editor.refresh_from_db()

        self.assertEqual(
            self.editor.first_name,
            "Original",
        )

        self.assertCountEqual(
            self.editor.groups.values_list(
                "name",
                flat=True,
            ),
            ["Editor"],
        )

        self.assertFalse(
            AuditLog.objects.exists()
        )

    def test_status_rolled_back_when_audit_fails(self):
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

        self.assertTrue(
            self.editor.is_active
        )

        self.assertFalse(
            AuditLog.objects.exists()
        )

    def test_password_rolled_back_when_audit_fails(self):
        original_hash = self.editor.password

        with patch(
            "apps.accounts.reset_password_views.record_user_event",
            side_effect=IntegrityError(
                "Simulated audit failure"
            ),
        ):
            with self.assertRaises(IntegrityError):
                self.client.post(
                    self.reset_url,
                    self.reset_payload,
                )

        self.editor.refresh_from_db()

        self.assertEqual(
            self.editor.password,
            original_hash,
        )

        self.assertTrue(
            self.editor.check_password(
                self.old_password
            )
        )

        self.assertFalse(
            self.editor.check_password(
                self.new_password
            )
        )

        self.assertFalse(
            AuditLog.objects.exists()
        )
