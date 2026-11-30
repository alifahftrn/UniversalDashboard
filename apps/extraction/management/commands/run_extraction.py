import uuid

from django.core.management.base import BaseCommand, CommandError

from apps.extraction.models import ExtractionJob, ExtractionRun
from apps.extraction.services import run_extraction_job


class Command(BaseCommand):
    help = "Jalankan extraction job secara CLI (untuk manual run atau scheduler/cron)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--job-id",
            type=str,
            help="UUID ExtractionJob tertentu yang ingin dijalankan.",
        )
        parser.add_argument(
            "--all-active",
            action="store_true",
            help="Jalankan semua ExtractionJob yang aktif.",
        )
        parser.add_argument(
            "--scheduled-only",
            action="store_true",
            help="Jika dipakai bersama --all-active, hanya jalankan job yang memiliki schedule_cron.",
        )
        parser.add_argument(
            "--chunksize",
            type=int,
            default=1000,
            help="Jumlah baris per batch (default: 1000).",
        )

    def handle(self, *args, **options):
        job_id = options.get("job_id")
        all_active = options.get("all_active")
        scheduled_only = options.get("scheduled_only")
        chunksize = options.get("chunksize") or 1000

        if not job_id and not all_active:
            raise CommandError("Sertakan --job-id <uuid> atau --all-active.")

        if job_id:
            try:
                job_uuid = uuid.UUID(job_id)
            except ValueError as exc:
                raise CommandError(f"Format UUID tidak valid: {job_id}") from exc

            job = ExtractionJob.objects.filter(id=job_uuid, is_active=True).first()
            if job is None:
                raise CommandError(f"ExtractionJob aktif dengan id {job_id} tidak ditemukan.")

            run = run_extraction_job(job, chunksize=chunksize)
            self._report_run(job, run)
            if run.status == ExtractionRun.Status.FAILED:
                raise CommandError(f"Extraction gagal: {run.error_message}")
            return

        jobs = ExtractionJob.objects.filter(is_active=True)
        if scheduled_only:
            jobs = jobs.exclude(schedule_cron="")

        total = jobs.count()
        if total == 0:
            self.stdout.write(self.style.WARNING("Tidak ada ExtractionJob yang memenuhi kriteria."))
            return

        failures = 0
        for job in jobs:
            run = run_extraction_job(job, chunksize=chunksize)
            self._report_run(job, run)
            if run.status == ExtractionRun.Status.FAILED:
                failures += 1

        if failures:
            raise CommandError(f"{failures} dari {total} extraction job gagal.")

    def _report_run(self, job: ExtractionJob, run: ExtractionRun) -> None:
        if run.status == ExtractionRun.Status.SUCCESS:
            self.stdout.write(
                self.style.SUCCESS(
                    f"[SUCCESS] {job.name} (run={run.id}): {run.rows_extracted} rows"
                )
            )
        else:
            self.stderr.write(
                self.style.ERROR(
                    f"[FAILED] {job.name} (run={run.id}): {run.error_message}"
                )
            )
