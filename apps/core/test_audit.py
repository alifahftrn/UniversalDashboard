
from django.contrib.auth import get_user_model
from django.db import transaction
from django.test import TestCase

from apps.core.audit_service import record_user_event
from apps.core.models import AuditLog


User = get_user_model()


class AuditServiceTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.actor = User.objects.create_user(
            username="audit_admin"
        )

        cls.target = User.objects.create_user(
            username="audit_editor"
        )

    def test_create_audit_event(self):
        event = record_user_event(
            actor=self.actor,
            target=self.target,
            action=AuditLog.Action.CREATE_USER,
        )

        event.refresh_from_db()

        self.assertEqual(
            event.actor_id,
            str(self.actor.pk),
        )

        self.assertEqual(
            event.actor_username,
            self.actor.username,
        )

        self.assertEqual(
            event.target_id,
            str(self.target.pk),
        )

        self.assertEqual(
            event.target_username,
            self.target.username,
        )

        self.assertEqual(
            event.action,
            AuditLog.Action.CREATE_USER,
        )

        self.assertIsNotNone(
            event.created_at
        )

        self.assertEqual(
            AuditLog.objects.count(),
            1,
        )

    def test_role_change_details(self):
        event = record_user_event(
            actor=self.actor,
            target=self.target,
            action=AuditLog.Action.CHANGE_ROLE,
            previous_role="Editor",
            new_role="Viewer",
        )

        event.refresh_from_db()

        self.assertEqual(
            event.previous_role,
            "Editor",
        )

        self.assertEqual(
            event.new_role,
            "Viewer",
        )

    def test_invalid_action_rejected(self):
        with self.assertRaises(ValueError):
            record_user_event(
                actor=self.actor,
                target=self.target,
                action="INVALID_ACTION",
            )

        self.assertFalse(
            AuditLog.objects.exists()
        )

    def test_invalid_role_change_rejected(self):
        for previous_role, new_role in (
            ("Unknown", "Viewer"),
            ("Editor", "Unknown"),
            ("Editor", "Editor"),
            ("", "Viewer"),
        ):
            with self.subTest(
                previous_role=previous_role,
                new_role=new_role,
            ):
                with self.assertRaises(ValueError):
                    record_user_event(
                        actor=self.actor,
                        target=self.target,
                        action=AuditLog.Action.CHANGE_ROLE,
                        previous_role=previous_role,
                        new_role=new_role,
                    )

        self.assertFalse(
            AuditLog.objects.exists()
        )

    def test_unexpected_role_details_rejected(self):
        with self.assertRaises(ValueError):
            record_user_event(
                actor=self.actor,
                target=self.target,
                action=AuditLog.Action.RESET_PASSWORD,
                previous_role="Editor",
                new_role="Viewer",
            )

        self.assertFalse(
            AuditLog.objects.exists()
        )

    def test_transaction_rollback(self):
        with self.assertRaises(RuntimeError):
            with transaction.atomic():
                self.target.is_active = False

                self.target.save(
                    update_fields=["is_active"]
                )

                record_user_event(
                    actor=self.actor,
                    target=self.target,
                    action=AuditLog.Action.DEACTIVATE_USER,
                )

                raise RuntimeError(
                    "Simulated transaction failure"
                )

        self.target.refresh_from_db()

        self.assertTrue(
            self.target.is_active
        )

        self.assertFalse(
            AuditLog.objects.exists()
        )
