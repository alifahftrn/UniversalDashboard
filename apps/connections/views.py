import json
import uuid
from datetime import timezone
from functools import wraps
from typing import Any

from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods

from apps.connections.models import Connection
from apps.core.views import get_page_context
from apps.connections.services import (
    ConnectionEncryptionError,
    create_connection,
    delete_connection,
    get_connection_adapter,
    run_test_connection,
    update_connection,
)
from apps.connections.services.adapters import AdapterError, SchemaFetchError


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


def _format_utc(dt) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _serialize_connection(connection: Connection) -> dict[str, Any]:
    """Serialisasi Connection ke dict aman (tanpa credential/password)."""
    return {
        "id": str(connection.id),
        "name": connection.name,
        "engine": connection.engine,
        "host": connection.host,
        "port": connection.port,
        "database": connection.database,
        "username": connection.username,
        "options": connection.options,
        "is_active": connection.is_active,
        "created_at": _format_utc(connection.created_at),
        "updated_at": _format_utc(connection.updated_at),
    }


def _parse_json_body(request) -> dict[str, Any] | None:
    """Parse JSON body sebagai dict; kembalikan None jika tidak valid."""
    try:
        data = json.loads(request.body.decode("utf-8") or "{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    return data


def _validate_port(port: Any) -> int | None:
    """Validasi port adalah integer 1..65535 (bukan bool)."""
    if isinstance(port, bool) or not isinstance(port, int):
        return None
    if 1 <= port <= 65535:
        return port
    return None


@_api_login_required
@require_http_methods(["GET", "POST"])
def connection_list_create(request):
    """
    GET  /api/v1/connections/  -> Daftar koneksi milik user.
    POST /api/v1/connections/  -> Tambah koneksi baru.
    """
    if request.method == "GET":
        include_inactive = request.GET.get("include_inactive", "").lower() == "true"
        qs = Connection.objects.filter(owner=request.user)
        if not include_inactive:
            qs = qs.filter(is_active=True)
        return JsonResponse({"data": [_serialize_connection(c) for c in qs]})

    payload = _parse_json_body(request)
    if payload is None:
        return _error_response("INVALID_JSON", "Body JSON tidak valid.", status=400)

    required_fields = ("name", "engine", "host", "port", "database", "username", "password")
    missing = [f for f in required_fields if payload.get(f) in (None, "")]
    if missing:
        return _error_response(
            "VALIDATION_ERROR",
            f"Field wajib tidak boleh kosong: {', '.join(missing)}.",
            status=400,
        )

    engine = payload["engine"]
    if engine not in Connection.Engine.values:
        return _error_response(
            "INVALID_ENGINE",
            f"Engine '{engine}' tidak valid. Pilihan: {', '.join(Connection.Engine.values)}.",
            status=400,
        )

    port = _validate_port(payload["port"])
    if port is None:
        return _error_response(
            "INVALID_PORT",
            "Port harus berupa integer antara 1 dan 65535.",
            status=400,
        )

    options = payload.get("options", {})
    if not isinstance(options, dict):
        return _error_response(
            "INVALID_OPTIONS",
            "Field 'options' harus berupa JSON object.",
            status=400,
        )

    is_active = payload.get("is_active", True)
    if not isinstance(is_active, bool):
        return _error_response(
            "INVALID_IS_ACTIVE",
            "Field 'is_active' harus berupa boolean.",
            status=400,
        )

    try:
        connection = create_connection(
            owner=request.user,
            name=str(payload["name"]).strip(),
            engine=engine,
            host=str(payload["host"]).strip(),
            port=port,
            database=str(payload["database"]).strip(),
            username=str(payload["username"]).strip(),
            password=str(payload["password"]),
            options=options,
            is_active=is_active,
        )
    except ConnectionEncryptionError as exc:
        return _error_response("ENCRYPTION_ERROR", str(exc), status=500)

    return JsonResponse({"data": _serialize_connection(connection)}, status=201)


def connection_detail(request, connection_id):
    """
    GET    /api/v1/connections/<id>/ -> Detail koneksi.
    PATCH  /api/v1/connections/<id>/ -> Update koneksi.
    DELETE /api/v1/connections/<id>/ -> Soft-delete koneksi.
    """
    connection = Connection.objects.filter(id=connection_id, owner=request.user).first()
    if connection is None:
        return _error_response("NOT_FOUND", "Koneksi tidak ditemukan.", status=404)

    if request.method == "GET":
        return JsonResponse({"data": _serialize_connection(connection)})


@_api_login_required
@require_http_methods(["POST"])
def connection_test(request, connection_id):
    """
    POST /api/v1/connections/<id>/test/ -> Uji koneksi & simpan ke ConnectionLog.
    """
    connection = Connection.objects.filter(id=connection_id, owner=request.user).first()
    if connection is None:
        return _error_response("NOT_FOUND", "Koneksi tidak ditemukan.", status=404)

    result = run_test_connection(connection, tested_by=request.user)
    return JsonResponse(
        {
            "data": {
                "connection_id": str(connection.id),
                "status": "success" if result.success else "failed",
                "success": result.success,
                "latency_ms": result.latency_ms,
                "message": result.message,
            }
        }
    )


@ensure_csrf_cookie
def connections_page(request):
    """
    GET /connections/ -> Halaman UI Database Connections (menggantikan placeholder).
    """
    if not request.user.is_authenticated:
        return redirect(f"/admin/login/?next={request.path}")

    context = get_page_context("database-connections")
    context["engine_choices"] = Connection.Engine.choices
    return render(request, "connections/index.html", context)


@_api_login_required
@require_http_methods(["GET"])
def connection_schemas(request, connection_id):
    """GET /api/v1/connections/<id>/schemas/ -> Daftar schema pada koneksi."""
    connection = Connection.objects.filter(id=connection_id, owner=request.user).first()
    if connection is None:
        return _error_response("NOT_FOUND", "Koneksi tidak ditemukan.", status=404)

    try:
        adapter = get_connection_adapter(connection)
        schemas = adapter.get_schemas()
    except SchemaFetchError as exc:
        return _error_response("SCHEMA_FETCH_ERROR", str(exc), status=502)
    except (AdapterError, ConnectionEncryptionError) as exc:
        return _error_response("ADAPTER_ERROR", str(exc), status=400)

    return JsonResponse({
        "data": {
            "connection_id": str(connection.id),
            "schemas": schemas,
        }
    })


@_api_login_required
@require_http_methods(["GET"])
def connection_tables(request, connection_id, schema_name):
    """GET /api/v1/connections/<id>/schemas/<schema>/tables/ -> Daftar tabel."""
    connection = Connection.objects.filter(id=connection_id, owner=request.user).first()
    if connection is None:
        return _error_response("NOT_FOUND", "Koneksi tidak ditemukan.", status=404)

    try:
        adapter = get_connection_adapter(connection)
        tables = adapter.get_tables(schema_name)
    except SchemaFetchError as exc:
        return _error_response("SCHEMA_FETCH_ERROR", str(exc), status=502)
    except (AdapterError, ConnectionEncryptionError) as exc:
        return _error_response("ADAPTER_ERROR", str(exc), status=400)

    return JsonResponse({
        "data": {
            "connection_id": str(connection.id),
            "schema": schema_name,
            "tables": tables,
        }
    })


@_api_login_required
@require_http_methods(["GET"])
def connection_columns(request, connection_id, schema_name, table_name):
    """GET /api/v1/connections/<id>/schemas/<schema>/tables/<table>/columns/ -> Daftar kolom."""
    connection = Connection.objects.filter(id=connection_id, owner=request.user).first()
    if connection is None:
        return _error_response("NOT_FOUND", "Koneksi tidak ditemukan.", status=404)

    try:
        adapter = get_connection_adapter(connection)
        columns = adapter.get_columns(schema_name, table_name)
    except SchemaFetchError as exc:
        return _error_response("SCHEMA_FETCH_ERROR", str(exc), status=502)
    except (AdapterError, ConnectionEncryptionError) as exc:
        return _error_response("ADAPTER_ERROR", str(exc), status=400)

    return JsonResponse({
        "data": {
            "connection_id": str(connection.id),
            "schema": schema_name,
            "table": table_name,
            "columns": [col.to_dict() for col in columns],
        }
    })


@ensure_csrf_cookie
def explorer_page(request):
    """
    GET /explorer/ -> Halaman UI Database Explorer (menggantikan placeholder).
    """
    if not request.user.is_authenticated:
        return redirect(f"/admin/login/?next={request.path}")

    context = get_page_context("database-explorer")
    return render(request, "connections/explorer.html", context)

    if request.method == "DELETE":
        delete_connection(connection)
        return JsonResponse({"data": {"id": str(connection.id), "deleted": True}})

    # PATCH
    payload = _parse_json_body(request)
    if payload is None:
        return _error_response("INVALID_JSON", "Body JSON tidak valid.", status=400)

    update_fields: dict[str, Any] = {}

    for str_field in ("name", "host", "database", "username"):
        if str_field in payload:
            val = payload[str_field]
            if not isinstance(val, str) or not val.strip():
                return _error_response(
                    "VALIDATION_ERROR",
                    f"Field '{str_field}' harus berupa string tidak kosong.",
                    status=400,
                )
            update_fields[str_field] = val.strip()

    if "engine" in payload:
        engine = payload["engine"]
        if engine not in Connection.Engine.values:
            return _error_response(
                "INVALID_ENGINE",
                f"Engine '{engine}' tidak valid. Pilihan: {', '.join(Connection.Engine.values)}.",
                status=400,
            )
        update_fields["engine"] = engine

    if "port" in payload:
        port = _validate_port(payload["port"])
        if port is None:
            return _error_response(
                "INVALID_PORT",
                "Port harus berupa integer antara 1 dan 65535.",
                status=400,
            )
        update_fields["port"] = port

    if "options" in payload:
        if not isinstance(payload["options"], dict):
            return _error_response(
                "INVALID_OPTIONS",
                "Field 'options' harus berupa JSON object.",
                status=400,
            )
        update_fields["options"] = payload["options"]

    if "is_active" in payload:
        if not isinstance(payload["is_active"], bool):
            return _error_response(
                "INVALID_IS_ACTIVE",
                "Field 'is_active' harus berupa boolean.",
                status=400,
            )
        update_fields["is_active"] = payload["is_active"]

    password = payload.get("password")
    if password is not None and not isinstance(password, str):
        return _error_response(
            "VALIDATION_ERROR",
            "Field 'password' harus berupa string.",
            status=400,
        )

    try:
        update_connection(connection, password=password, **update_fields)
    except ConnectionEncryptionError as exc:
        return _error_response("ENCRYPTION_ERROR", str(exc), status=500)

    return JsonResponse({"data": _serialize_connection(connection)})


@_api_login_required
@require_http_methods(["POST"])
def connection_test(request, connection_id):
    """
    POST /api/v1/connections/<id>/test/ -> Uji koneksi & simpan ke ConnectionLog.
    """
    connection = Connection.objects.filter(id=connection_id, owner=request.user).first()
    if connection is None:
        return _error_response("NOT_FOUND", "Koneksi tidak ditemukan.", status=404)

    result = run_test_connection(connection, tested_by=request.user)
    return JsonResponse(
        {
            "data": {
                "connection_id": str(connection.id),
                "status": "success" if result.success else "failed",
                "success": result.success,
                "latency_ms": result.latency_ms,
                "message": result.message,
            }
        }
    )


@ensure_csrf_cookie
def connections_page(request):
    """
    GET /connections/ -> Halaman UI Database Connections (menggantikan placeholder).
    """
    if not request.user.is_authenticated:
        return redirect(f"/admin/login/?next={request.path}")

    context = get_page_context("database-connections")
    context["engine_choices"] = Connection.Engine.choices
    return render(request, "connections/index.html", context)


@_api_login_required
@require_http_methods(["GET"])
def connection_schemas(request, connection_id):
    """GET /api/v1/connections/<id>/schemas/ -> Daftar schema pada koneksi."""
    connection = Connection.objects.filter(id=connection_id, owner=request.user).first()
    if connection is None:
        return _error_response("NOT_FOUND", "Koneksi tidak ditemukan.", status=404)

    try:
        adapter = get_connection_adapter(connection)
        schemas = adapter.get_schemas()
    except SchemaFetchError as exc:
        return _error_response("SCHEMA_FETCH_ERROR", str(exc), status=502)
    except (AdapterError, ConnectionEncryptionError) as exc:
        return _error_response("ADAPTER_ERROR", str(exc), status=400)

    return JsonResponse({
        "data": {
            "connection_id": str(connection.id),
            "schemas": schemas,
        }
    })


@_api_login_required
@require_http_methods(["GET"])
def connection_tables(request, connection_id, schema_name):
    """GET /api/v1/connections/<id>/schemas/<schema>/tables/ -> Daftar tabel."""
    connection = Connection.objects.filter(id=connection_id, owner=request.user).first()
    if connection is None:
        return _error_response("NOT_FOUND", "Koneksi tidak ditemukan.", status=404)

    try:
        adapter = get_connection_adapter(connection)
        tables = adapter.get_tables(schema_name)
    except SchemaFetchError as exc:
        return _error_response("SCHEMA_FETCH_ERROR", str(exc), status=502)
    except (AdapterError, ConnectionEncryptionError) as exc:
        return _error_response("ADAPTER_ERROR", str(exc), status=400)

    return JsonResponse({
        "data": {
            "connection_id": str(connection.id),
            "schema": schema_name,
            "tables": tables,
        }
    })


@_api_login_required
@require_http_methods(["GET"])
def connection_columns(request, connection_id, schema_name, table_name):
    """GET /api/v1/connections/<id>/schemas/<schema>/tables/<table>/columns/ -> Daftar kolom."""
    connection = Connection.objects.filter(id=connection_id, owner=request.user).first()
    if connection is None:
        return _error_response("NOT_FOUND", "Koneksi tidak ditemukan.", status=404)

    try:
        adapter = get_connection_adapter(connection)
        columns = adapter.get_columns(schema_name, table_name)
    except SchemaFetchError as exc:
        return _error_response("SCHEMA_FETCH_ERROR", str(exc), status=502)
    except (AdapterError, ConnectionEncryptionError) as exc:
        return _error_response("ADAPTER_ERROR", str(exc), status=400)

    return JsonResponse({
        "data": {
            "connection_id": str(connection.id),
            "schema": schema_name,
            "table": table_name,
            "columns": [col.to_dict() for col in columns],
        }
    })


@ensure_csrf_cookie
def explorer_page(request):
    """
    GET /explorer/ -> Halaman UI Database Explorer (menggantikan placeholder).
    """
    if not request.user.is_authenticated:
        return redirect(f"/admin/login/?next={request.path}")

    context = get_page_context("database-explorer")
    return render(request, "connections/explorer.html", context)
