"""
PostgreSQLAdapter — implementasi BaseAdapter untuk sumber PostgreSQL.

Menggunakan SQLAlchemy (psycopg v3 driver) untuk semua operasi.
Koneksi selalu dibuka dan ditutup per operasi (tidak ada persistent pool)
karena sumber eksternal bersifat read-only dan aksesnya tidak sering.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Iterator

import pandas as pd
import sqlalchemy as sa
from sqlalchemy import text

from .base import BaseAdapter, ColumnInfo, TestConnectionResult
from .exceptions import (
    ConnectionTestError,
    QueryExecutionError,
    SchemaFetchError,
)

if TYPE_CHECKING:
    from apps.connections.models import Connection


# Schema bawaan PostgreSQL yang disembunyikan dari explorer.
_SYSTEM_SCHEMAS = frozenset({
    "information_schema",
    "pg_catalog",
    "pg_toast",
    "pg_temp_1",
    "pg_toast_temp_1",
})


class PostgreSQLAdapter(BaseAdapter):
    """
    Adapter untuk koneksi ke database PostgreSQL eksternal.

    Parameters
    ----------
    connection : Connection
        Instance model Connection dari database internal.
    password : str
        Password plain-text yang sudah didekripsi oleh connection_service.
        Jangan kirim langsung dari field `password_encrypted`.
    """

    def __init__(self, connection: "Connection", password: str) -> None:
        super().__init__(connection)
        self._engine = self._build_engine(password)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _build_engine(self, password: str) -> sa.Engine:
        """
        Bangun SQLAlchemy engine dari konfigurasi Connection.
        Driver: psycopg (v3).
        """
        c = self._connection
        url = sa.engine.URL.create(
            drivername="postgresql+psycopg",
            username=c.username,
            password=password,
            host=c.host,
            port=c.port,
            database=c.database,
        )
        # pool_pre_ping=True agar koneksi stale tidak dipakai.
        # connect_args: timeout 10 detik agar tidak hang lama.
        return sa.create_engine(
            url,
            pool_pre_ping=True,
            connect_args={"connect_timeout": 10},
            # Sumber eksternal read-only: matikan autocommit supaya
            # tidak ada transaksi yang tidak sengaja terbuka.
            execution_options={"isolation_level": "AUTOCOMMIT"},
        )

    def _connect(self) -> sa.Connection:
        """Buka koneksi baru dari engine."""
        return self._engine.connect()

    # ------------------------------------------------------------------
    # A: test_connection
    # ------------------------------------------------------------------

    def test_connection(self) -> TestConnectionResult:
        """
        Buka koneksi, jalankan SELECT 1, ukur latency, lalu tutup.

        Returns
        -------
        TestConnectionResult
            success=True jika berhasil, beserta latency dan pesan.

        Raises
        ------
        ConnectionTestError
            Jika koneksi gagal dibuka.
        """
        start = time.monotonic()
        try:
            with self._connect() as conn:
                conn.execute(text("SELECT 1"))
            latency_ms = int((time.monotonic() - start) * 1000)
            return TestConnectionResult(
                success=True,
                latency_ms=latency_ms,
                message=f"Koneksi berhasil ({latency_ms} ms).",
            )
        except Exception as exc:
            raise ConnectionTestError(
                f"Gagal terhubung ke {self._connection.host}:{self._connection.port} "
                f"— {type(exc).__name__}."
            ) from exc

    # ------------------------------------------------------------------
    # B: get_schemas
    # ------------------------------------------------------------------

    def get_schemas(self) -> list[str]:
        """
        Ambil daftar schema yang tersedia, kecuali schema sistem PostgreSQL.

        Returns
        -------
        list[str]
            Nama schema diurutkan alfabet.

        Raises
        ------
        SchemaFetchError
        """
        sql = text("""
            SELECT schema_name
            FROM information_schema.schemata
            ORDER BY schema_name
        """)
        try:
            with self._connect() as conn:
                rows = conn.execute(sql).fetchall()
            return [
                row[0] for row in rows
                if row[0] not in _SYSTEM_SCHEMAS
            ]
        except Exception as exc:
            raise SchemaFetchError(
                f"Gagal mengambil daftar schema: {type(exc).__name__}."
            ) from exc

    # ------------------------------------------------------------------
    # C: get_tables
    # ------------------------------------------------------------------

    def get_tables(self, schema: str) -> list[str]:
        """
        Ambil daftar tabel (dan view) dalam satu schema.

        Parameters
        ----------
        schema : str
            Nama schema.

        Returns
        -------
        list[str]
            Nama tabel/view diurutkan alfabet.

        Raises
        ------
        SchemaFetchError
        """
        sql = text("""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = :schema
              AND table_type IN ('BASE TABLE', 'VIEW')
            ORDER BY table_name
        """)
        try:
            with self._connect() as conn:
                rows = conn.execute(sql, {"schema": schema}).fetchall()
            return [row[0] for row in rows]
        except Exception as exc:
            raise SchemaFetchError(
                f"Gagal mengambil daftar tabel pada schema '{schema}': "
                f"{type(exc).__name__}."
            ) from exc

    # ------------------------------------------------------------------
    # D: get_columns
    # ------------------------------------------------------------------

    def get_columns(self, schema: str, table: str) -> list[ColumnInfo]:
        """
        Ambil metadata kolom dari satu tabel, berurutan sesuai posisi.

        Parameters
        ----------
        schema : str
            Nama schema.
        table : str
            Nama tabel.

        Returns
        -------
        list[ColumnInfo]
            Metadata tiap kolom (name, data_type, nullable).

        Raises
        ------
        SchemaFetchError
        """
        sql = text("""
            SELECT
                column_name,
                data_type,
                is_nullable
            FROM information_schema.columns
            WHERE table_schema = :schema
              AND table_name   = :table
            ORDER BY ordinal_position
        """)
        try:
            with self._connect() as conn:
                rows = conn.execute(sql, {"schema": schema, "table": table}).fetchall()
            return [
                ColumnInfo(
                    name=row[0],
                    data_type=row[1],
                    nullable=(row[2] == "YES"),
                )
                for row in rows
            ]
        except Exception as exc:
            raise SchemaFetchError(
                f"Gagal mengambil kolom tabel '{schema}.{table}': "
                f"{type(exc).__name__}."
            ) from exc

    # ------------------------------------------------------------------
    # E: fetch
    # ------------------------------------------------------------------

    def fetch(
        self,
        query: str,
        chunksize: int = 1000,
    ) -> Iterator[pd.DataFrame]:
        """
        Eksekusi query SELECT dan kembalikan data dalam chunk DataFrame.

        Parameters
        ----------
        query : str
            Query SQL read-only (SELECT).
        chunksize : int
            Jumlah baris per chunk. Default 1000.

        Yields
        ------
        pd.DataFrame
            Satu chunk data.

        Raises
        ------
        QueryExecutionError
            Jika query gagal atau bukan SELECT.
        """
        normalized = query.strip().upper()
        if not normalized.startswith("SELECT"):
            raise QueryExecutionError(
                "Hanya query SELECT yang diizinkan pada sumber eksternal."
            )
        try:
            with self._connect() as conn:
                chunks = pd.read_sql_query(
                    sql=text(query),
                    con=conn,
                    chunksize=chunksize,
                )
                yield from chunks
        except QueryExecutionError:
            raise
        except Exception as exc:
            raise QueryExecutionError(
                f"Gagal mengeksekusi query: {type(exc).__name__}."
            ) from exc
