import uuid
from django.db import models
from django.conf import settings

class Dataset(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="datasets", null=True, blank=True,)

    class Meta:
        db_table = '"app"."datasets"'
        ordering = ["-created_at"]

    def __str__(self):
        return self.name


class DatasetVersion(models.Model):
    STATUS_CHOICES = [
        ("raw", "Raw"),
        ("processing", "Processing"),
        ("validated", "Validated"),
        ("failed", "Failed"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    dataset = models.ForeignKey(
        Dataset,
        on_delete=models.CASCADE,
        related_name="versions",
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="raw")
    row_count = models.PositiveBigIntegerField(default=0)
    last_extracted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = '"app"."dataset_versions"'
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.dataset.name} - {self.status}"


class DatasetColumn(models.Model):
    TYPE_CHOICES = [
        ("string", "String"),
        ("integer", "Integer"),
        ("decimal", "Decimal"),
        ("boolean", "Boolean"),
        ("date", "Date"),
        ("datetime", "Datetime"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    version = models.ForeignKey(
        DatasetVersion,
        on_delete=models.CASCADE,
        related_name="columns",
    )
    key = models.CharField(max_length=255)
    type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    nullable = models.BooleanField(default=True)

    class Meta:
        db_table = '"app"."dataset_columns"'
        ordering = ["key"]
        constraints = [
            models.UniqueConstraint(
                fields=["version", "key"],
                name="unique_dataset_version_column",
            )
        ]

    def __str__(self):
        return self.key


class RawDatasetRow(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    version = models.ForeignKey(
        DatasetVersion,
        on_delete=models.CASCADE,
        related_name="raw_rows"
    )

    row_number = models.PositiveBigIntegerField()

    data = models.JSONField()

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = '"raw"."dataset_rows"'
        ordering = ["row_number"]

        constraints = [
            models.UniqueConstraint(
                fields=["version", "row_number"],
                name="unique_raw_version_row"
            )
        ]

    def __str__(self):
        return f"{self.version_id} - Row {self.row_number}"

class TransformedDatasetRow(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    version = models.ForeignKey(
        DatasetVersion,
        on_delete=models.CASCADE,
        related_name="transformed_rows"
    )

    row_number = models.PositiveBigIntegerField()

    data = models.JSONField()

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = '"staging"."dataset_rows"'
        ordering = ["row_number"]

        constraints = [
            models.UniqueConstraint(
                fields=["version", "row_number"],
                name="unique_staging_version_row"
            )
        ]

    def __str__(self):
        return f"{self.version_id} - Row {self.row_number}"

class ValidatedDatasetRow(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    version = models.ForeignKey(
        DatasetVersion,
        on_delete=models.CASCADE,
        related_name="validated_rows"
    )

    row_number = models.PositiveBigIntegerField()

    data = models.JSONField()

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = '"validated"."dataset_rows"'
        ordering = ["row_number"]

        constraints = [
            models.UniqueConstraint(
                fields=["version", "row_number"],
                name="unique_validated_version_row"
            )
        ]

    def __str__(self):
        return f"{self.version_id} - Row {self.row_number}"

class QuarantinedDatasetRow(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    version = models.ForeignKey(
        DatasetVersion,
        on_delete=models.CASCADE,
        related_name="quarantined_rows"
    )

    row_number = models.PositiveBigIntegerField()

    data = models.JSONField()

    errors = models.JSONField(default=list)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = '"quarantine"."dataset_rows"'
        ordering = ["row_number"]

        constraints = [
            models.UniqueConstraint(
                fields=["version", "row_number"],
                name="unique_quarantine_version_row"
            )
        ]

    def __str__(self):
        return f"{self.version_id} - Row {self.row_number}"

