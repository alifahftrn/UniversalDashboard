import uuid

from django.conf import settings
from django.db import models

from apps.connections.models import Connection


class FileUploadSource(models.Model):

    class FileType(models.TextChoices):
        CSV = "csv", "CSV"
        EXCEL = "excel", "Excel (.xlsx)"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="file_upload_sources",
    )
    name = models.CharField(max_length=120)
    file_type = models.CharField(
        max_length=10,
        choices=FileType.choices,
    )
    file = models.FileField(upload_to="extraction_sources/%Y/%m/")
    original_filename = models.CharField(max_length=255)
    file_size_bytes = models.BigIntegerField(default=0)
    delimiter = models.CharField(max_length=5, default=",")
    sheet_name = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "file_upload_sources"
        ordering = ["-created_at"]
        verbose_name = "File Upload Source"
        verbose_name_plural = "File Upload Sources"

    def __str__(self):
        return f"{self.name} ({self.get_file_type_display()})"


class ExtractionJob(models.Model):

    class SourceType(models.TextChoices):
        DATABASE = "database", "External Database"
        FILE = "file", "Uploaded File"

    class Mode(models.TextChoices):
        FULL = "full", "Full Refresh"
        INCREMENTAL = "incremental", "Incremental"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="extraction_jobs",
    )
    name = models.CharField(max_length=120)
    source_type = models.CharField(
        max_length=20,
        choices=SourceType.choices,
    )
    connection = models.ForeignKey(
        Connection,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="extraction_jobs",
    )
    file_source = models.ForeignKey(
        FileUploadSource,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="extraction_jobs",
    )
    source_schema = models.CharField(max_length=100, blank=True)
    source_table = models.CharField(max_length=100, blank=True)
    source_query = models.TextField(
        blank=True,
        help_text="Query SELECT kustom (opsional, jika tidak memilih satu tabel penuh).",
    )
    mode = models.CharField(
        max_length=20,
        choices=Mode.choices,
        default=Mode.FULL,
    )
    watermark_column = models.CharField(
        max_length=100,
        blank=True,
        help_text="Kolom acuan untuk mode incremental (misal updated_at atau id).",
    )
    last_watermark_value = models.CharField(max_length=255, blank=True)
    target_table = models.CharField(
        max_length=100,
        help_text="Nama tabel tujuan di schema raw (internal only).",
    )
    schedule_cron = models.CharField(
        max_length=100,
        blank=True,
        help_text="Ekspresi cron opsional (misal '0 * * * *').",
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "extraction_jobs"
        ordering = ["-created_at"]
        verbose_name = "Extraction Job"
        verbose_name_plural = "Extraction Jobs"

    def __str__(self):
        return f"{self.name} ({self.get_mode_display()})"


class ExtractionRun(models.Model):

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        RUNNING = "running", "Running"
        SUCCESS = "success", "Success"
        FAILED = "failed", "Failed"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    job = models.ForeignKey(
        ExtractionJob,
        on_delete=models.CASCADE,
        related_name="runs",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    triggered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="triggered_extraction_runs",
    )
    rows_extracted = models.BigIntegerField(default=0)
    error_message = models.TextField(blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "extraction_runs"
        ordering = ["-created_at"]
        verbose_name = "Extraction Run"
        verbose_name_plural = "Extraction Runs"

    def __str__(self):
        return f"{self.job.name} — {self.status} ({self.rows_extracted} rows)"
