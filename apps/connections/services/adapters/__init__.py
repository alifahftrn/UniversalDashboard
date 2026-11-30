"""
Adapter factory untuk koneksi eksternal.

Gunakan fungsi get_adapter() untuk mendapatkan instance adapter
yang sesuai berdasarkan engine pada object Connection.

Contoh penggunaan:
    adapter = get_adapter(connection, password="plain_password")
    result  = adapter.test_connection()
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .base import BaseAdapter
from .exceptions import AdapterError, ConnectionTestError, QueryExecutionError, SchemaFetchError
from .postgresql import PostgreSQLAdapter

if TYPE_CHECKING:
    from apps.connections.models import Connection


# ------------------------------------------------------------------
# Registry: engine choice → adapter class
# Tambahkan adapter baru di sini ketika sudah diimplementasi.
# ------------------------------------------------------------------

ADAPTER_REGISTRY: dict[str, type[BaseAdapter]] = {
    "postgresql": PostgreSQLAdapter,
    # "mysql"  : MySQLAdapter,    # TODO PIC 2 — belum diimplementasi
    # "mssql"  : MSSQLAdapter,    # TODO PIC 2 — belum diimplementasi
    # "oracle" : OracleAdapter,   # TODO PIC 2 — belum diimplementasi
}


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
        Jika engine pada Connection tidak didukung.
    """
    adapter_class = ADAPTER_REGISTRY.get(connection.engine)

    if adapter_class is None:
        supported = ", ".join(ADAPTER_REGISTRY.keys())
        raise AdapterError(
            f"Engine '{connection.engine}' tidak didukung. "
            f"Engine yang tersedia: {supported}."
        )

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
