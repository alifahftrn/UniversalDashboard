"""
BaseFileReader — interface untuk pembacaan file sumber lokal (CSV, Excel).

Semua reader mengembalikan baris data dalam bentuk chunk `list[dict[str, Any]]`
secara streaming agar hemat memori untuk file berukuran besar.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Iterator


class FileReadError(Exception):
    """Dilempar ketika file sumber tidak bisa dibuka, rusak, atau formatnya tidak valid."""


class BaseFileReader(ABC):
    """Abstract base class untuk semua file reader."""

    def __init__(self, file_path: str | Path) -> None:
        self.file_path = Path(file_path)
        if not self.file_path.exists() or not self.file_path.is_file():
            raise FileReadError(f"File tidak ditemukan: {self.file_path}")

    @abstractmethod
    def get_columns(self) -> list[str]:
        """Ambil daftar nama kolom (header) dari file."""

    @abstractmethod
    def read_chunks(self, chunksize: int = 1000) -> Iterator[list[dict[str, Any]]]:
        """Baca isi file secara streaming dan yield batch list[dict]."""
