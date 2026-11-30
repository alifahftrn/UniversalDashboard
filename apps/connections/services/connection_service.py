"""
Service layer untuk manajemen koneksi eksternal.

Mencakup:
  - Enkripsi & dekripsi password menggunakan Fernet (cryptography).
  - CRUD Connection (create, update, soft/hard delete).
  - Orkestrasi test connection dan pencatatan ke ConnectionLog.
"""

from __future__ import annotations

import base64
import hashlib
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings

from apps.connections.models import Connection, ConnectionLog
from apps.connections.services.adapters import AdapterError, BaseAdapter, get_adapter
from apps.connections.services.adapters.base import TestConnectionResult


class ConnectionEncryptionError(Exception):
    """Dilempar ketika enkripsi atau dekripsi password koneksi gagal."""


_UPDATABLE_FIELDS = frozenset({
    "name",
    "engine",
    "host",
    "port",
    "database",
    "username",
    "options",
    "is_active",
})


# ------------------------------------------------------------------
# Bagian A: Password Encryption / Decryption (Fernet)
# ------------------------------------------------------------------

def _get_fernet() -> Fernet:
    """
    Bangun instance Fernet dari DJANGO_SECRET_KEY.
    SHA-256 menghasilkan tepat 32 byte yang di-encode ke URL-safe base64
    sesuai spesifikasi kunci Fernet.
    """
    digest = hashlib.sha256(settings.SECRET_KEY.encode("utf-8")).digest()
    key = base64.urlsafe_b64encode(digest)
    return Fernet(key)


def encrypt_password(plain_password: str) -> str:
    """Enkripsi password plain-text menjadi token Fernet (UTF-8 string)."""
    if plain_password is None:
        raise ConnectionEncryptionError("Password tidak boleh None.")
    token = _get_fernet().encrypt(plain_password.encode("utf-8"))
    return token.decode("utf-8")


def decrypt_password(encrypted_password: str) -> str:
    """
    Dekripsi token Fernet kembali ke password plain-text.

    Raises
    ------
    ConnectionEncryptionError
        Jika token tidak valid atau kunci enkripsi berubah.
    """
    if not encrypted_password:
        raise ConnectionEncryptionError("Password terenkripsi kosong.")
    try:
        plain_bytes = _get_fernet().decrypt(encrypted_password.encode("utf-8"))
        return plain_bytes.decode("utf-8")
    except InvalidToken as exc:
        raise ConnectionEncryptionError(
            "Gagal mendekripsi password koneksi (token tidak valid)."
        ) from exc


# ------------------------------------------------------------------
# Bagian B: CRUD Service
# ------------------------------------------------------------------

def create_connection(
    *,
    owner: Any,
    name: str,
    engine: str,
    host: str,
    port: int,
    database: str,
    username: str,
    password: str,
    options: dict[str, Any] | None = None,
    is_active: bool = True,
) -> Connection:
    """Buat dan simpan Connection baru dengan password terenkripsi."""
    return Connection.objects.create(
        owner=owner,
        name=name,
        engine=engine,
        host=host,
        port=port,
        database=database,
        username=username,
        password_encrypted=encrypt_password(password),
        options=options if options is not None else {},
        is_active=is_active,
    )


def update_connection(
    connection: Connection,
    *,
    password: str | None = None,
    **fields: Any,
) -> Connection:
    """
    Perbarui field Connection yang diizinkan.
    Jika `password` diberikan (tidak None dan tidak kosong), re-enkripsi.
    """
    updated_fields: list[str] = []

    for field_name, value in fields.items():
        if field_name not in _UPDATABLE_FIELDS:
            raise ValueError(f"Field '{field_name}' tidak dapat diubah melalui service ini.")
        setattr(connection, field_name, value)
        updated_fields.append(field_name)

    if password is not None and password != "":
        connection.password_encrypted = encrypt_password(password)
        updated_fields.append("password_encrypted")

    if updated_fields:
        updated_fields.append("updated_at")
        connection.save(update_fields=updated_fields)

    return connection


def delete_connection(
    connection: Connection,
    *,
    hard_delete: bool = False,
) -> None:
    """Hapus koneksi secara soft-delete (default) atau hard-delete."""
    if hard_delete:
        connection.delete()
        return

    if connection.is_active:
        connection.is_active = False
        connection.save(update_fields=["is_active", "updated_at"])


# ------------------------------------------------------------------
# Bagian C: Adapter & Test Connection Orchestration
# ------------------------------------------------------------------

def get_connection_adapter(connection: Connection) -> BaseAdapter:
    """Dekripsi password lalu kembalikan instance adapter yang sesuai."""
    plain_password = decrypt_password(connection.password_encrypted)
    return get_adapter(connection, password=plain_password)


def save_connection_log(
    connection: Connection,
    result: TestConnectionResult,
    tested_by: Any = None,
) -> ConnectionLog:
    """Simpan hasil test connection ke tabel connection_logs."""
    status = (
        ConnectionLog.Status.SUCCESS
        if result.success
        else ConnectionLog.Status.FAILED
    )
    return ConnectionLog.objects.create(
        connection=connection,
        status=status,
        latency_ms=result.latency_ms,
        message=result.message,
        tested_by=tested_by,
    )


def run_test_connection(
    connection: Connection,
    tested_by: Any = None,
) -> TestConnectionResult:
    """
    Jalankan test connection menggunakan adapter, catat hasilnya
    ke ConnectionLog (baik sukses maupun gagal), lalu kembalikan hasil.
    """
    try:
        adapter = get_connection_adapter(connection)
        result = adapter.test_connection()
    except (AdapterError, ConnectionEncryptionError) as exc:
        result = TestConnectionResult(
            success=False,
            latency_ms=None,
            message=str(exc),
        )

    save_connection_log(connection, result, tested_by=tested_by)
    return result
