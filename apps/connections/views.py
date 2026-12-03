from typing import Any

from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods
from django.shortcuts import render

from apps.accounts.decorators import role_required
from apps.connections.models import Connection
from apps.connections.services import (
    ConnectionEncryptionError,
    create_connection,
    delete_connection,
    get_connection_adapter,
    run_test_connection,
    update_connection,
)
from apps.connections.services.adapters import AdapterError, SchemaFetchError
from apps.core.api.decorators import api_role_required
from apps.core.api.permissions import get_scoped_object, scope_objects
from apps.core.api.responses import api_error, api_success
from apps.core.api.validators import parse_json_body
from apps.core.views import get_page_context

from django.contrib import messages
from django.shortcuts import redirect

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
        "created_at": connection.created_at,
        "updated_at": connection.updated_at,
    }


def _validate_port(port: Any) -> int | None:
    """Validasi port adalah integer 1..65535 (bukan bool)."""
    if isinstance(port, bool) or not isinstance(port, int):
        return None
    if 1 <= port <= 65535:
        return port
    return None


@api_role_required("Admin")
@require_http_methods(["GET", "POST"])
def connection_list_create(request):
    """
    GET  /api/v1/connections/  -> Daftar koneksi milik user.
    POST /api/v1/connections/  -> Tambah koneksi baru.
    """
    if request.method == "GET":
        include_inactive = request.GET.get("include_inactive", "").lower() == "true"
        qs = scope_objects(
            Connection.objects.all(),
            request.user,
            owner_lookup="owner_id",
        )
        if not include_inactive:
            qs = qs.filter(is_active=True)
        return api_success(
            request,
            {"results": [_serialize_connection(c) for c in qs]},
        )

    payload = parse_json_body(request)

    required_fields = ("name", "engine", "host", "port", "database", "username", "password")
    missing = [f for f in required_fields if payload.get(f) in (None, "")]
    if missing:
        return api_error(
            request,
            code="INVALID_REQUEST",
            message=f"Field wajib tidak boleh kosong: {', '.join(missing)}.",
            status=400,
        )

    engine = payload["engine"]
    if engine not in Connection.Engine.values:
        return api_error(
            request,
            code="INVALID_REQUEST",
            message=f"Engine '{engine}' tidak valid. Pilihan: {', '.join(Connection.Engine.values)}.",
            status=400,
        )

    port = _validate_port(payload["port"])
    if port is None:
        return api_error(
            request,
            code="INVALID_REQUEST",
            message="Port harus berupa integer antara 1 dan 65535.",
            status=400,
        )

    options = payload.get("options", {})
    if not isinstance(options, dict):
        return api_error(
            request,
            code="INVALID_REQUEST",
            message="Field 'options' harus berupa JSON object.",
            status=400,
        )

    is_active = payload.get("is_active", True)
    if not isinstance(is_active, bool):
        return api_error(
            request,
            code="INVALID_REQUEST",
            message="Field 'is_active' harus berupa boolean.",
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
    except ConnectionEncryptionError:
        return api_error(
            request,
            code="INTERNAL_ERROR",
            message="Gagal mengenkripsi credential koneksi.",
            status=500,
        )

    return api_success(request, _serialize_connection(connection), status=201)


@api_role_required("Admin")
@require_http_methods(["GET", "PATCH", "DELETE"])
def connection_detail(request, connection_id):
    """
    GET    /api/v1/connections/<id>/ -> Detail koneksi.
    PATCH  /api/v1/connections/<id>/ -> Update koneksi.
    DELETE /api/v1/connections/<id>/ -> Soft-delete koneksi.
    """
    connection = get_scoped_object(
        Connection.objects.all(),
        request.user,
        connection_id,
        owner_lookup="owner_id",
    )

    if request.method == "GET":
        return api_success(request, _serialize_connection(connection))

    if request.method == "DELETE":
        delete_connection(connection)
        return api_success(request, {"id": str(connection.id), "deleted": True})

    # PATCH
    payload = parse_json_body(request)
    update_fields: dict[str, Any] = {}

    for str_field in ("name", "host", "database", "username"):
        if str_field in payload:
            val = payload[str_field]
            if not isinstance(val, str) or not val.strip():
                return api_error(
                    request,
                    code="INVALID_REQUEST",
                    message=f"Field '{str_field}' harus berupa string tidak kosong.",
                    status=400,
                )
            update_fields[str_field] = val.strip()

    if "engine" in payload:
        engine = payload["engine"]
        if engine not in Connection.Engine.values:
            return api_error(
                request,
                code="INVALID_REQUEST",
                message=f"Engine '{engine}' tidak valid. Pilihan: {', '.join(Connection.Engine.values)}.",
                status=400,
            )
        update_fields["engine"] = engine

    if "port" in payload:
        port = _validate_port(payload["port"])
        if port is None:
            return api_error(
                request,
                code="INVALID_REQUEST",
                message="Port harus berupa integer antara 1 dan 65535.",
                status=400,
            )
        update_fields["port"] = port

    if "options" in payload:
        if not isinstance(payload["options"], dict):
            return api_error(
                request,
                code="INVALID_REQUEST",
                message="Field 'options' harus berupa JSON object.",
                status=400,
            )
        update_fields["options"] = payload["options"]

    if "is_active" in payload:
        if not isinstance(payload["is_active"], bool):
            return api_error(
                request,
                code="INVALID_REQUEST",
                message="Field 'is_active' harus berupa boolean.",
                status=400,
            )
        update_fields["is_active"] = payload["is_active"]

    password = payload.get("password")
    if password is not None and not isinstance(password, str):
        return api_error(
            request,
            code="INVALID_REQUEST",
            message="Field 'password' harus berupa string.",
            status=400,
        )

    try:
        update_connection(connection, password=password, **update_fields)
    except ConnectionEncryptionError:
        return api_error(
            request,
            code="INTERNAL_ERROR",
            message="Gagal mengenkripsi credential koneksi.",
            status=500,
        )

    return api_success(request, _serialize_connection(connection))


@api_role_required("Admin")
@require_http_methods(["POST"])
def connection_test(request, connection_id):
    """
    POST /api/v1/connections/<id>/test/ -> Uji koneksi & simpan ke ConnectionLog.
    """
    connection = get_scoped_object(
        Connection.objects.all(),
        request.user,
        connection_id,
        owner_lookup="owner_id",
    )

    result = run_test_connection(connection, tested_by=request.user)
    return api_success(
        request,
        {
            "connection_id": str(connection.id),
            "status": "success" if result.success else "failed",
            "success": result.success,
            "latency_ms": result.latency_ms,
            "message": result.message,
        },
    )


@api_role_required("Admin")
@require_http_methods(["GET"])
def connection_schemas(request, connection_id):
    """GET /api/v1/connections/<id>/schemas/ -> Daftar schema pada koneksi."""
    connection = get_scoped_object(
        Connection.objects.all(),
        request.user,
        connection_id,
        owner_lookup="owner_id",
    )

    try:
        adapter = get_connection_adapter(connection)
        schemas = adapter.get_schemas()
    except SchemaFetchError as exc:
        return api_error(request, code="SERVICE_UNAVAILABLE", message=str(exc), status=503)
    except (AdapterError, ConnectionEncryptionError) as exc:
        return api_error(request, code="INVALID_REQUEST", message=str(exc), status=400)

    return api_success(
        request,
        {
            "connection_id": str(connection.id),
            "schemas": schemas,
        },
    )


@api_role_required("Admin")
@require_http_methods(["GET"])
def connection_tables(request, connection_id, schema_name):
    """GET /api/v1/connections/<id>/schemas/<schema>/tables/ -> Daftar tabel."""
    connection = get_scoped_object(
        Connection.objects.all(),
        request.user,
        connection_id,
        owner_lookup="owner_id",
    )

    try:
        adapter = get_connection_adapter(connection)
        tables = adapter.get_tables(schema_name)
    except SchemaFetchError as exc:
        return api_error(request, code="SERVICE_UNAVAILABLE", message=str(exc), status=503)
    except (AdapterError, ConnectionEncryptionError) as exc:
        return api_error(request, code="INVALID_REQUEST", message=str(exc), status=400)

    return api_success(
        request,
        {
            "connection_id": str(connection.id),
            "schema": schema_name,
            "tables": tables,
        },
    )


@api_role_required("Admin")
@require_http_methods(["GET"])
def connection_columns(request, connection_id, schema_name, table_name):
    """GET /api/v1/connections/<id>/schemas/<schema>/tables/<table>/columns/ -> Daftar kolom."""
    connection = get_scoped_object(
        Connection.objects.all(),
        request.user,
        connection_id,
        owner_lookup="owner_id",
    )

    try:
        adapter = get_connection_adapter(connection)
        columns = adapter.get_columns(schema_name, table_name)
    except SchemaFetchError as exc:
        return api_error(request, code="SERVICE_UNAVAILABLE", message=str(exc), status=503)
    except (AdapterError, ConnectionEncryptionError) as exc:
        return api_error(request, code="INVALID_REQUEST", message=str(exc), status=400)

    return api_success(
        request,
        {
            "connection_id": str(connection.id),
            "schema": schema_name,
            "table": table_name,
            "columns": [col.to_dict() for col in columns],
        },
    )


@role_required("Admin")
@ensure_csrf_cookie
def connections_page(request):
    if not request.user.is_authenticated:
        return redirect(f"/admin/login/?next={request.path}")

    # ✅ TAMBAHKAN request.user di sini
    context = get_page_context("database-connections", request.user)
    context["engine_choices"] = Connection.Engine.choices
    return render(request, "connections/index.html", context)

@role_required("Admin")
@ensure_csrf_cookie
def explorer_page(request):
    if not request.user.is_authenticated:
        return redirect(f"/admin/login/?next={request.path}")

    # ✅ TAMBAHKAN request.user di sini
    context = get_page_context("database-explorer", request.user)
    return render(request, "connections/explorer.html", context)