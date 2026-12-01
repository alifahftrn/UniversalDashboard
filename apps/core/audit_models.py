import uuid

from django.db import models


class AuditLog(models.Model):

    class Action(models.TextChoices):
        CREATE_USER = "CREATE_USER", "Create User"
        UPDATE_USER = "UPDATE_USER", "Update User"
        CHANGE_ROLE = "CHANGE_ROLE", "Change Role"
        ACTIVATE_USER = "ACTIVATE_USER", "Activate User"
        DEACTIVATE_USER = "DEACTIVATE_USER", "Deactivate User"
        RESET_PASSWORD = "RESET_PASSWORD", "Reset Password"

    class Role(models.TextChoices):
        ADMIN = "Admin", "Admin"
        EDITOR = "Editor", "Editor"
        VIEWER = "Viewer", "Viewer"
        UNASSIGNED = "Unassigned", "Unassigned"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    actor_id = models.CharField(
        max_length=64,
    )

    actor_username = models.CharField(
        max_length=150,
    )

    target_id = models.CharField(
        max_length=64,
    )

    target_username = models.CharField(
        max_length=150,
    )

    action = models.CharField(
        max_length=40,
        choices=Action.choices,
    )

    previous_role = models.CharField(
        max_length=20,
        choices=Role.choices,
        blank=True,
        default="",
    )

    new_role = models.CharField(
        max_length=20,
        choices=Role.choices,
        blank=True,
        default="",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    class Meta:
        db_table = "audit_logs"

        ordering = [
            "-created_at",
            "-id",
        ]

        indexes = [
            models.Index(
                fields=["-created_at"],
                name="audit_created_idx",
            ),
            models.Index(
                fields=["action", "-created_at"],
                name="audit_action_time_idx",
            ),
            models.Index(
                fields=["actor_id", "-created_at"],
                name="audit_actor_time_idx",
            ),
            models.Index(
                fields=["target_id", "-created_at"],
                name="audit_target_time_idx",
            ),
        ]