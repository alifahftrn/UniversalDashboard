import json
import uuid
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.connections.services import create_connection
from apps.extraction.models import ExtractionJob, ExtractionRun

User = get_user_model()


class ExtractionApiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="leni_ext_api", password="secret")
        self.other_user = User.objects.create_user(username="other_ext_api", password="secret")
        self.extractions_url = reverse("extraction:list-create")
        self.conn = create_connection(
            owner=self.user,
            name="Source PG",
            engine="postgresql",
            host="localhost",
            port=5432,
            database="source_db",
            username="ro",
            password="pw",
        )

    def test_unauthenticated_returns_401(self):
        res = self.client.post(self.extractions_url, data="{}", content_type="application/json")
        self.assertEqual(res.status_code, 401)
        self.assertEqual(res.json()["error"]["code"], "UNAUTHORIZED")

    def test_trigger_extraction_and_poll_job_status(self):
        self.client.force_login(self.user)

        def fake_run(job, triggered_by=None, chunksize=1000):
            return ExtractionRun.objects.create(
                job=job,
                status=ExtractionRun.Status.SUCCESS,
                triggered_by=triggered_by,
                rows_extracted=42,
                started_at=timezone.now(),
                finished_at=timezone.now(),
            )

        with patch("apps.extraction.views.run_extraction_job", side_effect=fake_run):
            post_res = self.client.post(
                self.extractions_url,
                data=json.dumps({
                    "name": "Orders Extract",
                    "connection_id": str(self.conn.id),
                    "source_schema": "public",
                    "source_table": "orders",
                    "mode": "full",
                }),
                content_type="application/json",
            )

        self.assertEqual(post_res.status_code, 201)
        data = post_res.json()["data"]
        self.assertEqual(data["status"], "success")
        self.assertEqual(data["rows_extracted"], 42)
        self.assertNotIn("target_table", data)

        # Poll GET /api/v1/jobs/<id>/
        job_url = reverse("api-job-status", args=[uuid.UUID(data["job_id"])])
        get_res = self.client.get(job_url)
        self.assertEqual(get_res.status_code, 200)
        self.assertEqual(get_res.json()["data"]["job_id"], data["job_id"])
        self.assertEqual(get_res.json()["data"]["rows_extracted"], 42)

        # Ownership check
        self.client.force_login(self.other_user)
        self.assertEqual(self.client.get(job_url).status_code, 404)

    def test_upload_rejects_unsupported_extension(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        self.client.force_login(self.user)
        bad_file = SimpleUploadedFile("bad.txt", b"hello", content_type="text/plain")
        res = self.client.post(
            reverse("extraction:upload"),
            {"name": "Bad", "file": bad_file},
        )
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json()["error"]["code"], "INVALID_FILE_TYPE")

    def test_data_sources_page_renders_when_authenticated(self):
        self.assertEqual(self.client.get("/data-sources/").status_code, 302)
        self.client.force_login(self.user)
        res = self.client.get("/data-sources/")
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Data Sources")
        self.assertContains(res, "Upload CSV / Excel")
