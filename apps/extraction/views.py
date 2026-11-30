import json
import uuid
from datetime import timezone
from functools import wraps
from typing import Any

from pathlib import Path

from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods

from apps.connections.models import Connection
from apps.core.views import get_page_context
from apps.extraction.models import ExtractionJob, ExtractionRun, FileUploadSource
from apps.extraction.services import run_extraction_job


def _error_response(code: str, message: str, status: int) -> JsonResponse:
    """Kembalikan response error JSON sesuai kontrak errors-v1.json."""
    return JsonResponse(
        {
            "error": {
                "code": code,
                "message": message,
                "request_id": str(uuid.uuid4()),
            }
        },
        status=status,
    )


def _api_login_required(view_func):
    """Pastikan user terautentikasi; kembalikan 401 JSON (bukan redirect)."""
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return _error_response(
                "UNAUTHORIZED",
                "Autentikasi diperlukan untuk mengakses endpoint ini.",
                status=401,
            )
        return view_func(request, *args, **kwargs)
    return _wrapped


def _format_utc(dt) -> str | None:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _serialize_job_definition(job: ExtractionJob) -> dict[str, Any]:
    """Serialisasi ExtractionJob tanpa mengekspos target_table fisik."""
    latest_run = job.runs.first()
    return {
        "extraction_id": str(job.id),
        "name": job.name,
        "source_type": job.source_type,
        "connection_id": str(job.connection_id) if job.connection_id else None,
        "file_source_id": str(job.file_source_id) if job.file_source_id else None,
        "source_schema": job.source_schema,
        "source_table": job.source_table,
        "mode": job.mode,
        "is_active": job.is_active,
        "latest_run": _serialize_run(latest_run) if latest_run else None,
        "created_at": _format_utc(job.created_at),
        "updated_at": _format_utc(job.updated_at),
    }


def _serialize_run(run: ExtractionRun) -> dict[str, Any]:
    """Serialisasi ExtractionRun untuk kontrak GET /api/v1/jobs/{id}/."""
    return {
        "job_id": str(run.id),
        "extraction_id": str(run.job_id),
        "status": run.status,
        "rows_extracted": run.rows_extracted,
        "error_message": run.error_message or None,
        "started_at": _format_utc(run.started_at),
        "finished_at": _format_utc(run.finished_at),
        "created_at": _format_utc(run.created_at),
    }


def _parse_json_body(request) -> dict[str, Any] | None:
    try:
        data = json.loads(request.body.decode("utf-8") or "{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    return data


@_api_login_required
@require_http_methods(["GET", "POST"])
def extraction_list_create(request):
    """
    GET  /api/v1/extractions/ -> Daftar konfigurasi ekstraksi milik user.
    POST /api/v1/extractions/ -> Trigger job ekstraksi (existing job_id atau baru).
    """
    if request.method == "GET":
        jobs = ExtractionJob.objects.filter(owner=request.user, is_active=True)
        return JsonResponse({"data": [_serialize_job_definition(j) for j in jobs]})

    payload = _parse_json_body(request)
    if payload is None:
        return _error_response("INVALID_JSON", "Body JSON tidak valid.", status=400)

    # Opsi A: Trigger existing ExtractionJob via job_id / extraction_id
    existing_id = payload.get("extraction_id") or payload.get("job_id")
    if existing_id:
        try:
            job_uuid = uuid.UUID(str(existing_id))
        except ValueError:
            return _error_response("INVALID_ID", "Format UUID tidak valid.", status=400)

        job = ExtractionJob.objects.filter(id=job_uuid, owner=request.user, is_active=True).first()
        if job is None:
            return _error_response("NOT_FOUND", "Extraction job tidak ditemukan.", status=404)

        run = run_extraction_job(job, triggered_by=request.user)
        return JsonResponse({"data": _serialize_run(run)}, status=201)

    # Opsi B: Buat ExtractionJob database baru lalu langsung jalankan
    connection_id = payload.get("connection_id")
    if not connection_id:
        return _error_response(
            "VALIDATION_ERROR",
            "Sertakan `extraction_id` atau `connection_id`.",
            status=400,
        )

    try:
        conn_uuid = uuid.UUID(str(connection_id))
    except ValueError:
        return _error_response("INVALID_ID", "Format `connection_id` tidak valid.", status=400)

    conn = Connection.objects.filter(id=conn_uuid, owner=request.user, is_active=True).first()
    if conn is None:
        return _error_response("NOT_FOUND", "Koneksi tidak ditemukan.", status=404)

    source_table = str(payload.get("source_table") or "").strip()
    source_query = str(payload.get("source_query") or "").strip()
    if not source_table and not source_query:
        return _error_response(
            "VALIDATION_ERROR",
            "Sertakan `source_table` atau `source_query`.",
            status=400,
        )

    mode = payload.get("mode", ExtractionJob.Mode.FULL)
    if mode not in ExtractionJob.Mode.values:
        return _error_response(
            "INVALID_MODE",
            f"Mode '{mode}' tidak valid. Pilihan: {', '.join(ExtractionJob.Mode.values)}.",
            status=400,
        )

    name = str(payload.get("name") or f"Extract {source_table or 'custom_query'}").strip()
    job = ExtractionJob.objects.create(
        owner=request.user,
        name=name,
        source_type=ExtractionJob.SourceType.DATABASE,
        connection=conn,
        source_schema=str(payload.get("source_schema") or "").strip(),
        source_table=source_table,
        source_query=source_query,
        mode=mode,
        watermark_column=str(payload.get("watermark_column") or "").strip(),
        target_table=f"raw_{uuid.uuid4().hex[:12]}",
    )

    run = run_extraction_job(job, triggered_by=request.user)
    return JsonResponse({"data": _serialize_run(run)}, status=201)


@_api_login_required
@require_http_methods(["GET"])
def job_status(request, run_id):
    """
    GET /api/v1/jobs/<uuid:run_id>/ -> Status eksekusi job ekstraksi.
    """
    run = (
        ExtractionRun.objects.select_related("job")
        .filter(id=run_id, job__owner=request.user)
        .first()
    )
    if run is None:
        return _error_response("NOT_FOUND", "Job tidak ditemukan.", status=404)

    return JsonResponse({"data": _serialize_run(run)})


@_api_login_required
@require_http_methods(["POST"])
def extraction_upload(request):
    """
    POST /api/v1/extractions/upload/ -> Upload CSV/Excel, buat job, lalu jalankan.
    """
    uploaded_file = request.FILES.get("file")
    if uploaded_file is None:
        return _error_response("VALIDATION_ERROR", "File wajib diunggah.", status=400)

    ext = Path(uploaded_file.name).suffix.lower()
    if ext == ".csv":
        file_type = FileUploadSource.FileType.CSV
    elif ext == ".xlsx":
        file_type = FileUploadSource.FileType.EXCEL
    else:
        return _error_response(
            "INVALID_FILE_TYPE",
            "Format file tidak didukung. Gunakan .csv atau .xlsx.",
            status=400,
        )

    name = (request.POST.get("name") or Path(uploaded_file.name).stem).strip()
    delimiter = (request.POST.get("delimiter") or ",").strip() or ","
    sheet_name = (request.POST.get("sheet_name") or "").strip()

    file_source = FileUploadSource.objects.create(
        owner=request.user,
        name=name,
        file_type=file_type,
        file=uploaded_file,
        original_filename=uploaded_file.name,
        file_size_bytes=uploaded_file.size or 0,
        delimiter=delimiter[:1],
        sheet_name=sheet_name,
    )

    job = ExtractionJob.objects.create(
        owner=request.user,
        name=name,
        source_type=ExtractionJob.SourceType.FILE,
        file_source=file_source,
        mode=ExtractionJob.Mode.FULL,
        target_table=f"raw_{uuid.uuid4().hex[:12]}",
    )

    run = run_extraction_job(job, triggered_by=request.user)
    return JsonResponse({"data": _serialize_run(run)}, status=201)


@ensure_csrf_cookie
def data_sources_page(request):
    """
    GET /data-sources/ -> Halaman UI Data Sources (menggantikan placeholder).
    """
    if not request.user.is_authenticated:
        return redirect(f"/admin/login/?next={request.path}")

    context = get_page_context("data-sources")
    return render(request, "extraction/data_sources.html", context)
