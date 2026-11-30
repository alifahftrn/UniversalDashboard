"""
Kustom exception untuk adapter koneksi eksternal.

Semua error dari adapter di-wrap ke sini agar tidak ada
detail internal (credential, stack trace SQLAlchemy, dsb.)
yang bocor ke view/API layer.
"""


class AdapterError(Exception):
    """
    Base exception untuk semua error yang berasal dari adapter.
    Gunakan subclass di bawah untuk error yang lebih spesifik.
    """


class ConnectionTestError(AdapterError):
    """
    Dilempar ketika test_connection() gagal terhubung ke sumber.
    Contoh: host tidak ditemukan, kredensial salah, timeout.
    """


class SchemaFetchError(AdapterError):
    """
    Dilempar ketika get_schemas(), get_tables(), atau get_columns()
    gagal mengambil metadata dari sumber.
    """


class QueryExecutionError(AdapterError):
    """
    Dilempar ketika fetch() gagal mengeksekusi query pada sumber.
    """
