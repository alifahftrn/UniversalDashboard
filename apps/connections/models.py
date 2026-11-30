import uuid

from django.conf import settings
from django.db import models


class Connection(models.Model):

    class Engine(models.TextChoices):
        POSTGRESQL = "postgresql", "PostgreSQL"
        MYSQL = "mysql", "MySQL / MariaDB"
        MSSQL = "mssql", "SQL Server (MSSQL)"
        ORACLE = "oracle", "Oracle"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="connections",
    )
    name = models.CharField(max_length=100)
    engine = models.CharField(
        max_length=20,
        choices=Engine.choices,
    )
    host = models.CharField(max_length=255)
    port = models.PositiveIntegerField()
    database = models.CharField(max_length=100)
    username = models.CharField(max_length=100)
    # WARNING: password disimpan terenkripsi oleh connection_service sebelum save.
    # Jangan pernah simpan plain-text ke field ini secara langsung.
    password_encrypted = models.TextField()
    options = models.JSONField(
        default=dict,
        blank=True,
        help_text="Opsi tambahan spesifik engine, misal SSL, schema, dsb.",
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "connections"
        ordering = ["-created_at"]
        verbose_name = "Connection"
        verbose_name_plural = "Connections"

    def __str__(self):
        return f"{self.name} ({self.get_engine_display()})"


class ConnectionLog(models.Model):

    class Status(models.TextChoices):
        SUCCESS = "success", "Success"
        FAILED = "failed", "Failed"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    connection = models.ForeignKey(
        Connection,
        on_delete=models.CASCADE,
        related_name="logs",
    )
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
    )
    latency_ms = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Waktu respons test connection dalam milidetik.",
    )
    message = models.TextField(
        blank=True,
        help_text="Pesan sukses atau detail error.",
    )
    tested_at = models.DateTimeField(auto_now_add=True)
    tested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="connection_tests",
    )

    class Meta:
        db_table = "connection_logs"
        ordering = ["-tested_at"]
        verbose_name = "Connection Log"
        verbose_name_plural = "Connection Logs"

    def __str__(self):
        return f"{self.connection.name} — {self.status} @ {self.tested_at:%Y-%m-%d %H:%M}"
