
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.core.audit_service import record_user_event
from apps.core.models import AuditLog


User = get_user_model()


class AuditViewTests(TestCase):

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

        cls.superuser = User.objects.create_superuser(
            username="log_superuser",
            password="Violet!Cedar92#Orbit",
        )

        cls.admin = User.objects.create_user(
            username="log_admin"
        )

        cls.editor = User.objects.create_user(
            username="log_editor"
        )

        cls.viewer = User.objects.create_user(
            username="log_viewer"
        )

        cls.no_role = User.objects.create_user(
            username="log_no_role"
        )

        cls.admin.groups.add(admin_group)
        cls.editor.groups.add(editor_group)
        cls.viewer.groups.add(viewer_group)

        cls.create_event = record_user_event(
            actor=cls.admin,
            target=cls.editor,
            action=AuditLog.Action.CREATE_USER,
        )

        cls.role_event = record_user_event(
            actor=cls.superuser,
            target=cls.viewer,
            action=AuditLog.Action.CHANGE_ROLE,
            previous_role="Editor",
            new_role="Viewer",
        )

        cls.reset_event = record_user_event(
            actor=cls.admin,
            target=cls.viewer,
            action=AuditLog.Action.RESET_PASSWORD,
        )

        now = timezone.now()

        for event, minutes in (
            (cls.create_event, 3),
            (cls.role_event, 2),
            (cls.reset_event, 1),
        ):
            AuditLog.objects.filter(pk=event.pk).update(
                created_at=now - timedelta(minutes=minutes)
            )

    def setUp(self):
        self.url = reverse("core:activity-logs")

    def test_anonymous_redirected_to_login(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 302)

        self.assertIn(
            reverse("accounts:login"),
            response["Location"],
        )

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

    def test_admin_can_view_logs(self):
        self.client.force_login(self.admin)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        self.assertTemplateUsed(
            response,
            "accounts/activity_logs.html",
        )

        self.assertContains(response, "Activity Logs")
        self.assertContains(response, "Create User")
        self.assertContains(response, "Change Role")
        self.assertContains(response, "Reset Password")

        self.assertEqual(
            response.context["page_obj"].paginator.count,
            3,
        )

    def test_superuser_can_view_logs(self):
        self.client.force_login(self.superuser)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

    def test_search_actor_and_target(self):
        self.client.force_login(self.admin)

        for search, expected in (
            ("LOG_ADMIN", 2),
            ("log_viewer", 2),
            ("log_editor", 1),
        ):
            with self.subTest(search=search):
                response = self.client.get(
                    self.url,
                    {"q": search},
                )

                self.assertEqual(
                    response.status_code,
                    200,
                )

                self.assertEqual(
                    response.context[
                        "page_obj"
                    ].paginator.count,
                    expected,
                )

    def test_filter_by_action(self):
        self.client.force_login(self.admin)

        response = self.client.get(
            self.url,
            {"action": AuditLog.Action.CHANGE_ROLE},
        )

        logs = list(response.context["page_obj"])

        self.assertEqual(len(logs), 1)

        self.assertEqual(
            logs[0].pk,
            self.role_event.pk,
        )

        self.assertEqual(
            logs[0].previous_role,
            "Editor",
        )

        self.assertEqual(
            logs[0].new_role,
            "Viewer",
        )

    def test_combined_search_and_filter(self):
        self.client.force_login(self.admin)

        response = self.client.get(
            self.url,
            {
                "q": "log_viewer",
                "action": AuditLog.Action.RESET_PASSWORD,
            },
        )

        logs = list(response.context["page_obj"])

        self.assertEqual(len(logs), 1)

        self.assertEqual(
            logs[0].pk,
            self.reset_event.pk,
        )

    def test_invalid_action_filter_ignored(self):
        self.client.force_login(self.admin)

        response = self.client.get(
            self.url,
            {"action": "INVALID_ACTION"},
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.context["action_filter"],
            "",
        )

        self.assertEqual(
            response.context["page_obj"].paginator.count,
            3,
        )

    def test_pagination_and_ordering(self):
        self.client.force_login(self.admin)

        for _ in range(22):
            record_user_event(
                actor=self.admin,
                target=self.editor,
                action=AuditLog.Action.UPDATE_USER,
            )

        first_response = self.client.get(
            self.url,
            {"page": 1},
        )

        second_response = self.client.get(
            self.url,
            {"page": 2},
        )

        first_page = first_response.context["page_obj"]
        second_page = second_response.context["page_obj"]

        first_ids = [log.pk for log in first_page]
        second_ids = [log.pk for log in second_page]

        self.assertEqual(len(first_ids), 20)
        self.assertEqual(len(second_ids), 5)

        self.assertFalse(
            set(first_ids) & set(second_ids)
        )

        expected_ids = list(
            AuditLog.objects.order_by(
                "-created_at",
                "-id",
            ).values_list("pk", flat=True)
        )

        self.assertEqual(
            first_ids + second_ids,
            expected_ids,
        )

        self.assertEqual(
            second_ids[-1],
            self.create_event.pk,
        )

    def test_write_methods_rejected(self):
        self.client.force_login(self.admin)

        for method in (
            self.client.post,
            self.client.put,
            self.client.patch,
            self.client.delete,
        ):
            response = method(self.url)

            self.assertEqual(
                response.status_code,
                405,
            )

        self.assertEqual(
            AuditLog.objects.count(),
            3,
        )

    def test_sensitive_page_not_cached(self):
        self.client.force_login(self.admin)

        response = self.client.get(self.url)

        self.assertIn(
            "no-store",
            response["Cache-Control"],
        )

    def test_empty_search_results(self):
        self.client.force_login(self.admin)

        response = self.client.get(
            self.url,
            {"q": "nonexistent_user_999"},
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.context["page_obj"].paginator.count,
            0,
        )

        self.assertContains(
            response,
            "No activity logs found.",
        )
