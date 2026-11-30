import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase, override_settings

from apps.extraction.models import ExtractionJob, ExtractionRun, FileUploadSource
from apps.extraction.services import RawBatchWriter, run_extraction_job
from apps.extraction.services.batch_writer import (
    BatchWriteError,
    sanitize_column_name,
    validate_identifier,
)
from apps.extraction.services.extraction_service import _build_database_query

User = get_user_model()


class BatchWriterHelperTests(unittest.TestCase):
    def test_validate_identifier_accepts_valid(self):
        self.assertEqual(validate_identifier("raw_sales_2026"), "raw_sales_2026")

    def test_validate_identifier_rejects_sql_injection(self):
        with self.assertRaises(BatchWriteError):
            validate_identifier("sales; DROP TABLE users;--")

    def test_sanitize_column_name(self):
        self.assertEqual(sanitize_column_name("Total Amount ($)"), "total_amount____")
        self.assertEqual(sanitize_column_name("2026_sales"), "col_2026_sales")

    def test_build_database_query_incremental(self):
        job = ExtractionJob(
            name="Test DB",
            source_type=ExtractionJob.SourceType.DATABASE,
            source_schema="public",
            source_table="orders",
            mode=ExtractionJob.Mode.INCREMENTAL,
            watermark_column="updated_at",
            last_watermark_value="2026-11-30T00:00:00Z",
            target_table="raw_orders",
        )
        sql = _build_database_query(job)
        self.assertEqual(
            sql,
            'SELECT * FROM "public"."orders" WHERE "updated_at" > \'2026-11-30T00:00:00Z\' ORDER BY "updated_at" ASC',
        )


class ExtractionServiceIntegrationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="leni_ext", password="secret")
        self.media_dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.media_dir, ignore_errors=True)

    def test_run_extraction_job_from_csv_fixture(self):
        fixture_path = Path(settings.BASE_DIR) / "tests" / "fixtures" / "raw_demo.csv"
        raw_bytes = fixture_path.read_bytes()

        with override_settings(MEDIA_ROOT=self.media_dir):
            file_source = FileUploadSource.objects.create(
                owner=self.user,
                name="Demo CSV",
                file_type=FileUploadSource.FileType.CSV,
                file=SimpleUploadedFile("raw_demo.csv", raw_bytes, content_type="text/csv"),
                original_filename="raw_demo.csv",
                file_size_bytes=len(raw_bytes),
            )
            job = ExtractionJob.objects.create(
                owner=self.user,
                name="Extract Demo CSV",
                source_type=ExtractionJob.SourceType.FILE,
                file_source=file_source,
                mode=ExtractionJob.Mode.FULL,
                target_table="demo_vendor_raw",
            )

            run = run_extraction_job(job, triggered_by=self.user, chunksize=2)

        self.assertEqual(run.status, ExtractionRun.Status.SUCCESS)
        self.assertEqual(run.rows_extracted, 5)
        self.assertIsNotNone(run.started_at)
        self.assertIsNotNone(run.finished_at)

        with connection.cursor() as cursor:
            cursor.execute('SELECT vendor, amount FROM "raw"."demo_vendor_raw" ORDER BY ctid')
            rows = cursor.fetchall()

        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0], ("A", "500000.00"))
        self.assertEqual(rows[3], ("C", "INVALID"))
        self.assertEqual(rows[4], (None, "250000.00"))

    def test_run_extraction_job_records_failed_status_on_error(self):
        job = ExtractionJob.objects.create(
            owner=self.user,
            name="Broken Job",
            source_type=ExtractionJob.SourceType.FILE,
            file_source=None,
            mode=ExtractionJob.Mode.FULL,
            target_table="broken_raw",
        )
        run = run_extraction_job(job, triggered_by=self.user)
        self.assertEqual(run.status, ExtractionRun.Status.FAILED)
        self.assertIn("file_source", run.error_message)
