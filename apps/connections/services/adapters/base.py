"""
BaseAdapter — interface / kontrak yang wajib diimplementasi
oleh semua adapter koneksi eksternal (PostgreSQL, MySQL, dsb.).

Setiap adapter menerima object Connection dari model Django,
lalu menyediakan operasi standar:
  - test_connection : uji konektivitas
  - get_schemas     : daftar schema yang tersedia
  - get_tables      : daftar tabel dalam satu schema
  - get_columns     : daftar kolom dalam satu tabel
  - fetch           : eksekusi query, kembalikan data dalam chunk
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Iterator

if TYPE_CHECKING:
    import pandas as pd
    from apps.connections.models import Connection


class TestConnectionResult:
    """
    Hasil dari test_connection().

    Attributes
    ----------
    success : bool
        True jika koneksi berhasil dibuka.
    latency_ms : int | None
        Waktu respons dalam milidetik, atau None jika gagal.
    message : str
        Pesan sukses atau detail error yang aman ditampilkan ke user.
    """

    def __init__(
        self,
        success: bool,
        latency_ms: int | None,
        message: str,
    ) -> None:
        self.success = success
        self.latency_ms = latency_ms
        self.message = message

    def __repr__(self) -> str:
        return (
            f"TestConnectionResult("
            f"success={self.success}, "
            f"latency_ms={self.latency_ms}, "
            f"message={self.message!r})"
        )


class ColumnInfo:
    """
    Metadata satu kolom dari get_columns().

    Attributes
    ----------
    name : str
        Nama kolom.
    data_type : str
        Tipe data kolom sesuai sumber (misal 'varchar', 'integer').
    nullable : bool
        True jika kolom menerima nilai NULL.
    """

    def __init__(self, name: str, data_type: str, nullable: bool) -> None:
        self.name = name
        self.data_type = data_type
        self.nullable = nullable

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "data_type": self.data_type,
            "nullable": self.nullable,
        }

    def __repr__(self) -> str:
        return (
            f"ColumnInfo("
            f"name={self.name!r}, "
            f"data_type={self.data_type!r}, "
            f"nullable={self.nullable})"
        )


class BaseAdapter(ABC):
    """
    Abstract base class untuk semua adapter koneksi eksternal.

    Subclass wajib mengimplementasi semua @abstractmethod di bawah.
    Jangan pernah menyimpan credential plain-text di luar __init__.
    """

    def __init__(self, connection: "Connection") -> None:
        """
        Parameters
        ----------
        connection : Connection
            Instance model Connection yang sudah ter-load dari database.
            Password tersedia via property yang didekripsi oleh service layer,
            bukan langsung dari field `password_encrypted`.
        """
        self._connection = connection

    # ------------------------------------------------------------------
    # Wajib diimplementasi oleh tiap adapter
    # ------------------------------------------------------------------

    @abstractmethod
    def test_connection(self) -> TestConnectionResult:
        """
        Buka koneksi ke sumber, ukur latency, lalu tutup.

        Returns
        -------
        TestConnectionResult
            Berisi success, latency_ms, dan message.

        Raises
        ------
        ConnectionTestError
            Jika koneksi gagal dibuka karena alasan apapun.
        """

    @abstractmethod
    def get_schemas(self) -> list[str]:
        """
        Ambil daftar schema yang tersedia di sumber.

        Returns
        -------
        list[str]
            Nama-nama schema, diurutkan alfabet.

        Raises
        ------
        SchemaFetchError
            Jika query metadata gagal.
        """

    @abstractmethod
    def get_tables(self, schema: str) -> list[str]:
        """
        Ambil daftar nama tabel dalam satu schema.

        Parameters
        ----------
        schema : str
            Nama schema yang ingin dieksplorasi.

        Returns
        -------
        list[str]
            Nama-nama tabel, diurutkan alfabet.

        Raises
        ------
        SchemaFetchError
            Jika query metadata gagal.
        """

    @abstractmethod
    def get_columns(self, schema: str, table: str) -> list[ColumnInfo]:
        """
        Ambil daftar kolom beserta tipe dan nullable-nya.

        Parameters
        ----------
        schema : str
            Nama schema tempat tabel berada.
        table : str
            Nama tabel yang ingin diperiksa.

        Returns
        -------
        list[ColumnInfo]
            Metadata tiap kolom, berurutan sesuai posisi di tabel.

        Raises
        ------
        SchemaFetchError
            Jika query metadata gagal.
        """

    @abstractmethod
    def fetch(
        self,
        query: str,
        chunksize: int = 1000,
    ) -> Iterator[pd.DataFrame]:
        """
        Eksekusi query SQL pada sumber dan kembalikan hasilnya
        dalam bentuk iterator chunk DataFrame.

        Gunakan chunksize kecil untuk mencegah OOM pada dataset besar.

        Parameters
        ----------
        query : str
            Query SELECT yang akan dieksekusi. Read-only; tidak boleh
            mengandung perintah DML/DDL.
        chunksize : int
            Jumlah baris per chunk. Default 1000.

        Yields
        ------
        pd.DataFrame
            Satu chunk data.

        Raises
        ------
        QueryExecutionError
            Jika query gagal dieksekusi.
        """
