
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import connection, connections, close_old_connections
from django.test import Client, TransactionTestCase
from django.urls import reverse

from apps.core.models import AuditLog


User = get_user_model()


@skipUnless(
    connection.vendor == "postgresql",
    "Concurrency tests require PostgreSQL.",
)
class UserConcurrencyTests(TransactionTestCase):

    def setUp(self):
        admin_group, _ = Group.objects.get_or_create(
            name="Admin"
        )

        editor_group, _ = Group.objects.get_or_create(
            name="Editor"
        )

        Group.objects.get_or_create(
            name="Viewer"
        )

        self.admin_a = User.objects.create_user(
            username="concurrency_admin_a"
        )

        self.admin_b = User.objects.create_user(
            username="concurrency_admin_b"
        )

        self.target = User.objects.create_user(
            username="concurrency_editor",
            first_name="Original",
            last_name="Editor",
            email="editor@example.com",
        )

        self.admin_a.groups.add(admin_group)
        self.admin_b.groups.add(admin_group)
        self.target.groups.add(editor_group)

        self.deactivate_url = reverse(
            "core:user-status",
            args=[self.target.pk, "deactivate"],
        )

        self.activate_url = reverse(
            "core:user-status",
            args=[self.target.pk, "activate"],
        )

        self.edit_url = reverse(
            "core:user-edit",
            args=[self.target.pk],
        )

    def run_concurrent_requests(
        self,
        first_url,
        second_url,
        first_payload=None,
        second_payload=None,
    ):
        barrier = Barrier(2)

        def worker(actor_id, url, payload):
            close_old_connections()

            try:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SET lock_timeout = '5s'"
                    )

                    cursor.execute(
                        "SET statement_timeout = '15s'"
                    )

                actor = User.objects.get(
                    pk=actor_id
                )

                client = Client()

                client.force_login(actor)

                barrier.wait(timeout=10)

                response = client.post(
                    url,
                    data=payload or {},
                )

                return response.status_code

            finally:
                connections.close_all()

        with ThreadPoolExecutor(
            max_workers=2
        ) as executor:

            first = executor.submit(
                worker,
                self.admin_a.pk,
                first_url,
                first_payload,
            )

            second = executor.submit(
                worker,
                self.admin_b.pk,
                second_url,
                second_payload,
            )

            return (
                first.result(timeout=30),
                second.result(timeout=30),
            )

    def target_logs(self):
        return AuditLog.objects.filter(
            target_id=str(self.target.pk)
        )

    def test_concurrent_deactivation_is_idempotent(self):
        initial_version = self.target.session_version

        results = self.run_concurrent_requests(
            self.deactivate_url,
            self.deactivate_url,
        )

        self.assertEqual(
            results,
            (302, 302),
        )

        self.target.refresh_from_db()

        self.assertFalse(
            self.target.is_active
        )

        self.assertEqual(
            self.target.session_version,
            initial_version + 1,
        )

        self.assertEqual(
            self.target_logs().filter(
                action=AuditLog.Action.DEACTIVATE_USER
            ).count(),
            1,
        )

        self.assertEqual(
            self.target_logs().count(),
            1,
        )

    def test_concurrent_activation_is_idempotent(self):
        self.target.is_active = False

        self.target.save(
            update_fields=["is_active"]
        )

        initial_version = self.target.session_version

        results = self.run_concurrent_requests(
            self.activate_url,
            self.activate_url,
        )

        self.assertEqual(
            results,
            (302, 302),
        )

        self.target.refresh_from_db()

        self.assertTrue(
            self.target.is_active
        )

        self.assertEqual(
            self.target.session_version,
            initial_version + 1,
        )

        self.assertEqual(
            self.target_logs().filter(
                action=AuditLog.Action.ACTIVATE_USER
            ).count(),
            1,
        )

        self.assertEqual(
            self.target_logs().count(),
            1,
        )

    def test_concurrent_edit_preserves_role_consistency(self):
        first_payload = {
            "first_name": "FirstUpdate",
            "last_name": "Editor",
            "email": "editor@example.com",
            "role": "Viewer",
        }

        second_payload = {
            "first_name": "SecondUpdate",
            "last_name": "Editor",
            "email": "editor@example.com",
            "role": "Viewer",
        }

        results = self.run_concurrent_requests(
            self.edit_url,
            self.edit_url,
            first_payload,
            second_payload,
        )

        self.assertEqual(
            results,
            (302, 302),
        )

        self.target.refresh_from_db()

        self.assertIn(
            self.target.first_name,
            ["FirstUpdate", "SecondUpdate"],
        )

        self.assertCountEqual(
            self.target.groups.values_list(
                "name",
                flat=True,
            ),
            ["Viewer"],
        )

        role_log = self.target_logs().get(
            action=AuditLog.Action.CHANGE_ROLE
        )

        self.assertEqual(
            role_log.previous_role,
            "Editor",
        )

        self.assertEqual(
            role_log.new_role,
            "Viewer",
        )

        self.assertEqual(
            self.target_logs().filter(
                action=AuditLog.Action.UPDATE_USER
            ).count(),
            2,
        )

        self.assertEqual(
            self.target_logs().count(),
            3,
        )

    def test_competing_status_changes_remain_consistent(self):
        initial_version = self.target.session_version

        results = self.run_concurrent_requests(
            self.deactivate_url,
            self.activate_url,
        )

        self.assertEqual(
            results,
            (302, 302),
        )

        self.target.refresh_from_db()

        deactivate_count = self.target_logs().filter(
            action=AuditLog.Action.DEACTIVATE_USER
        ).count()

        activate_count = self.target_logs().filter(
            action=AuditLog.Action.ACTIVATE_USER
        ).count()

        self.assertEqual(
            deactivate_count,
            1,
        )

        if self.target.is_active:
            self.assertEqual(
                activate_count,
                1,
            )

            self.assertEqual(
                self.target.session_version,
                initial_version + 2,
            )

        else:
            self.assertEqual(
                activate_count,
                0,
            )

            self.assertEqual(
                self.target.session_version,
                initial_version + 1,
            )

        self.assertEqual(
            self.target_logs().count(),
            deactivate_count + activate_count,
        )
