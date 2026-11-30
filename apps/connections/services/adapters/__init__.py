"""
Adapter factory untuk koneksi eksternal.

Gunakan fungsi get_adapter() untuk mendapatkan instance adapter
yang sesuai berdasarkan engine pada object Connection.

Adapter konkret di-import secara lazy (hanya saat dibutuhkan), sehingga
mengimpor package ini tidak ikut memuat dependency berat seperti
pandas / SQLAlchemy / psycopg.

Contoh penggunaan:
    adapter = get_adapter(connection, password="plain_password")
    result  = adapter.test_connection()
"""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING

from .base import BaseAdapter
from .exceptions import AdapterError, ConnectionTestError, QueryExecutionError, SchemaFetchError

if TYPE_CHECKING:
    from apps.connections.models import Connection


# ------------------------------------------------------------------
# Registry: engine choice → (module path, nama class adapter)
# Tambahkan adapter baru di sini ketika sudah diimplementasi.
# Module path relatif terhadap package ini.
# ------------------------------------------------------------------

ADAPTER_REGISTRY: dict[str, tuple[str, str]] = {
    "postgresql": (".postgresql", "PostgreSQLAdapter"),
    # "mysql"  : (".mysql", "MySQLAdapter"),     # TODO PIC 2 — belum diimplementasi
    # "mssql"  : (".mssql", "MSSQLAdapter"),     # TODO PIC 2 — belum diimplementasi
    # "oracle" : (".oracle", "OracleAdapter"),   # TODO PIC 2 — belum diimplementasi
}


def _load_adapter_class(engine: str) -> type[BaseAdapter]:
    """
    Import modul adapter untuk `engine` secara lazy dan kembalikan class-nya.

    Raises
    ------
    AdapterError
        Jika engine tidak terdaftar, atau modul adapter gagal di-import
        (misalnya dependency-nya tidak tersedia / diblokir OS).
    """
    entry = ADAPTER_REGISTRY.get(engine)

    if entry is None:
        supported = ", ".join(ADAPTER_REGISTRY.keys())
        raise AdapterError(
            f"Engine '{engine}' tidak didukung. "
            f"Engine yang tersedia: {supported}."
        )

    module_path, class_name = entry

    try:
        module = import_module(module_path, package=__package__)
        return getattr(module, class_name)
    except ImportError as exc:
        raise AdapterError(
            f"Gagal memuat adapter untuk engine '{engine}': {exc}"
        ) from exc


# ------------------------------------------------------------------
# Factory function
# ------------------------------------------------------------------

def get_adapter(connection: "Connection", password: str) -> BaseAdapter:
    """
    Kembalikan instance adapter yang sesuai dengan engine koneksi.

    Parameters
    ----------
    connection : Connection
        Instance model Connection dari database internal.
    password : str
        Password plain-text yang sudah didekripsi oleh connection_service.

    Returns
    -------
    BaseAdapter
        Instance adapter siap pakai.

    Raises
    ------
    AdapterError
        Jika engine pada Connection tidak didukung, atau adapter
        gagal dimuat.
    """
    adapter_class = _load_adapter_class(connection.engine)
    return adapter_class(connection=connection, password=password)


__all__ = [
    "get_adapter",
    "ADAPTER_REGISTRY",
    "BaseAdapter",
    "AdapterError",
    "ConnectionTestError",
    "SchemaFetchError",
    "QueryExecutionError",
]