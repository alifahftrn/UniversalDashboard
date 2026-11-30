"""
RawBatchWriter — penulis data batch ke schema `raw` di PostgreSQL internal.

Semua kolom sumber disimpan sebagai TEXT di schema `raw` agar data kotor
(misal nilai 'INVALID' pada kolom angka) tetap terekstrak tanpa error,
lalu diproses dan divalidasi oleh PIC 3 di tahap transformation/validation.
"""

from __future__ import annotations

import re
from typing import Any

from django.db import connection

_IDENTIFIER_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")
_RAW_SCHEMA = "raw"


class BatchWriteError(Exception):
    """Dilempar ketika penulisan batch ke schema raw gagal."""


def validate_identifier(name: str, label: str = "identifier") -> str:
    """Validasi nama tabel/kolom agar aman dari SQL injection."""
    if not name or not _IDENTIFIER_RE.match(name):
        raise BatchWriteError(
            f"{label} '{name}' tidak valid. Gunakan huruf, angka, dan underscore saja."
        )
    return name


def sanitize_column_name(name: str) -> str:
    """Normalisasi nama kolom dari file/sumber menjadi identifier SQL yang valid."""
    cleaned = re.sub(r"[^a-zA-Z0-9_]", "_", name.strip())
    if not cleaned:
        raise BatchWriteError(f"Nama kolom '{name}' tidak valid.")
    if cleaned[0].isdigit():
        cleaned = f"col_{cleaned}"
    return cleaned.lower()


def _quote_ident(name: str) -> str:
    return f'"{name}"'


def _to_raw_text(value: Any) -> str | None:
    if value is None:
        return None
    return str(value)


class RawBatchWriter:
    """Menulis batch row (list[dict]) ke tabel tujuan di schema `raw`."""

    def __init__(self, schema: str = _RAW_SCHEMA) -> None:
        self.schema = validate_identifier(schema, "schema")

    def prepare_table(
        self,
        table_name: str,
        columns: list[str],
        *,
        mode: str = "full",
    ) -> list[str]:
        """
        Siapkan tabel di schema `raw`.

        - mode='full'        : DROP + CREATE ulang agar sesuai skema terbaru.
        - mode='incremental' : CREATE IF NOT EXISTS + tambah kolom baru jika ada.

        Returns
        -------
        list[str]
            Daftar nama kolom yang sudah disanitasi.
        """
        table = validate_identifier(table_name, "target_table")
        if not columns:
            raise BatchWriteError("Daftar kolom tidak boleh kosong.")

        safe_cols = [sanitize_column_name(col) for col in columns]
        if len(set(safe_cols)) != len(safe_cols):
            raise BatchWriteError("Terdapat nama kolom duplikat setelah sanitasi.")

        qualified_table = f"{_quote_ident(self.schema)}.{_quote_ident(table)}"
        col_defs = ", ".join(f"{_quote_ident(col)} TEXT" for col in safe_cols)

        with connection.cursor() as cursor:
            cursor.execute(f"CREATE SCHEMA IF NOT EXISTS {_quote_ident(self.schema)}")

            if mode == "full":
                cursor.execute(f"DROP TABLE IF EXISTS {qualified_table}")
                cursor.execute(
                    f"CREATE TABLE {qualified_table} ("
                    f"_uds_run_id TEXT, "
                    f"_uds_extracted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), "
                    f"{col_defs}"
                    f")"
                )
            elif mode == "incremental":
                cursor.execute(
                    f"CREATE TABLE IF NOT EXISTS {qualified_table} ("
                    f"_uds_run_id TEXT, "
                    f"_uds_extracted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), "
                    f"{col_defs}"
                    f")"
                )
                for col in safe_cols:
                    cursor.execute(
                        f"ALTER TABLE {qualified_table} "
                        f"ADD COLUMN IF NOT EXISTS {_quote_ident(col)} TEXT"
                    )
            else:
                raise BatchWriteError(f"Mode ekstraksi '{mode}' tidak didukung.")

        return safe_cols

    def write_batch(
        self,
        table_name: str,
        raw_columns: list[str],
        safe_columns: list[str],
        rows: list[dict[str, Any]],
        *,
        run_id: str | None = None,
    ) -> int:
        """Sisipkan satu batch baris ke tabel `raw.<table_name>`."""
        if not rows:
            return 0

        table = validate_identifier(table_name, "target_table")
        qualified_table = f"{_quote_ident(self.schema)}.{_quote_ident(table)}"

        insert_cols = ["_uds_run_id", *safe_columns]
        cols_sql = ", ".join(_quote_ident(col) for col in insert_cols)
        placeholders = ", ".join(["%s"] * len(insert_cols))
        sql = f"INSERT INTO {qualified_table} ({cols_sql}) VALUES ({placeholders})"

        params = [
            [run_id, *(_to_raw_text(row.get(raw_col)) for raw_col in raw_columns)]
            for row in rows
        ]

        with connection.cursor() as cursor:
            cursor.executemany(sql, params)

        return len(rows)
