"""
Service orkestrasi ekstraksi data dari sumber (Database / File) ke schema `raw`.
"""

from __future__ import annotations

import re
from typing import Any

from django.utils import timezone

from apps.connections.services import get_connection_adapter
from apps.extraction.models import ExtractionJob, ExtractionRun
from apps.extraction.services.batch_writer import RawBatchWriter, validate_identifier
from apps.extraction.services.file_readers import get_file_reader

_WATERMARK_VALUE_RE = re.compile(r"^[a-zA-Z0-9_\-:.\sT+]+$")


class ExtractionExecutionError(Exception):
    """Dilempar ketika konfigurasi job ekstraksi tidak valid."""


def _build_database_query(job: ExtractionJob) -> str:
    """Bangun query SELECT read-only untuk job bertipe database."""
    if job.source_query and job.source_query.strip():
        return job.source_query.strip()

    if not job.source_table:
        raise ExtractionExecutionError(
            "Job database harus memiliki `source_table` atau `source_query`."
        )

    table = validate_identifier(job.source_table, "source_table")
    if job.source_schema:
        schema = validate_identifier(job.source_schema, "source_schema")
        target = f'"{schema}"."{table}"'
    else:
        target = f'"{table}"'

    sql = f"SELECT * FROM {target}"

    if (
        job.mode == ExtractionJob.Mode.INCREMENTAL
        and job.watermark_column
        and job.last_watermark_value
    ):
        wm_col = validate_identifier(job.watermark_column, "watermark_column")
        wm_val = job.last_watermark_value.strip()
        if not _WATERMARK_VALUE_RE.match(wm_val):
            raise ExtractionExecutionError("Nilai watermark terakhir mengandung karakter tidak valid.")
        sql += f' WHERE "{wm_col}" > \'{wm_val}\' ORDER BY "{wm_col}" ASC'

    return sql


def _extract_from_file(
    job: ExtractionJob,
    run: ExtractionRun,
    writer: RawBatchWriter,
    chunksize: int,
) -> int:
    if job.file_source is None:
        raise ExtractionExecutionError("Job bertipe file harus memiliki `file_source`.")

    reader = get_file_reader(job.file_source)
    raw_columns = reader.get_columns()
    safe_columns = writer.prepare_table(job.target_table, raw_columns, mode=job.mode)

    total_rows = 0
    for batch in reader.read_chunks(chunksize=chunksize):
        total_rows += writer.write_batch(
            job.target_table,
            raw_columns,
            safe_columns,
            batch,
            run_id=str(run.id),
        )
    return total_rows


def _extract_from_database(
    job: ExtractionJob,
    run: ExtractionRun,
    writer: RawBatchWriter,
    chunksize: int,
) -> tuple[int, str | None]:
    if job.connection is None:
        raise ExtractionExecutionError("Job bertipe database harus memiliki `connection`.")

    adapter = get_connection_adapter(job.connection)
    query = _build_database_query(job)

    total_rows = 0
    raw_columns: list[str] | None = None
    safe_columns: list[str] | None = None
    latest_watermark: str | None = None

    for df_chunk in adapter.fetch(query, chunksize=chunksize):
        if df_chunk.empty:
            continue

        if raw_columns is None:
            raw_columns = [str(col) for col in df_chunk.columns]
            safe_columns = writer.prepare_table(job.target_table, raw_columns, mode=job.mode)

        records: list[dict[str, Any]] = (
            df_chunk.where(df_chunk.notna(), None).to_dict(orient="records")
        )
        total_rows += writer.write_batch(
            job.target_table,
            raw_columns,
            safe_columns,
            records,
            run_id=str(run.id),
        )

        if job.mode == ExtractionJob.Mode.INCREMENTAL and job.watermark_column in df_chunk.columns:
            wm_series = df_chunk[job.watermark_column].dropna()
            if not wm_series.empty:
                latest_watermark = str(wm_series.iloc[-1])

    return total_rows, latest_watermark


def run_extraction_job(
    job: ExtractionJob,
    *,
    triggered_by: Any = None,
    chunksize: int = 1000,
) -> ExtractionRun:
    """
    Jalankan satu ExtractionJob, tulis ke schema `raw`, dan catat hasilnya
    pada ExtractionRun.
    """
    run = ExtractionRun.objects.create(
        job=job,
        status=ExtractionRun.Status.RUNNING,
        triggered_by=triggered_by,
        started_at=timezone.now(),
    )
    writer = RawBatchWriter()

    try:
        latest_watermark: str | None = None
        if job.source_type == ExtractionJob.SourceType.FILE:
            total_rows = _extract_from_file(job, run, writer, chunksize)
        elif job.source_type == ExtractionJob.SourceType.DATABASE:
            total_rows, latest_watermark = _extract_from_database(job, run, writer, chunksize)
        else:
            raise ExtractionExecutionError(f"Source type '{job.source_type}' tidak didukung.")

        run.status = ExtractionRun.Status.SUCCESS
        run.rows_extracted = total_rows
        run.finished_at = timezone.now()
        run.save(update_fields=["status", "rows_extracted", "finished_at"])

        if latest_watermark is not None:
            job.last_watermark_value = latest_watermark
            job.save(update_fields=["last_watermark_value", "updated_at"])

    except Exception as exc:
        run.status = ExtractionRun.Status.FAILED
        run.error_message = str(exc)
        run.finished_at = timezone.now()
        run.save(update_fields=["status", "error_message", "finished_at"])

    return run
