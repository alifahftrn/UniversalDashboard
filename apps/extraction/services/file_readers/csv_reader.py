"""
CSVReader — pembaca file CSV berbasis modul standar `csv` dengan streaming chunk.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Iterator

from .base import BaseFileReader, FileReadError

_ENCODINGS = ("utf-8-sig", "utf-8", "cp1252", "latin-1")


def _normalize_cell(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    return value


class CSVReader(BaseFileReader):
    """Reader untuk file CSV dengan deteksi encoding otomatis."""

    def __init__(self, file_path: str | Path, delimiter: str = ",") -> None:
        super().__init__(file_path)
        if not delimiter or len(delimiter) != 1:
            raise FileReadError("Delimiter CSV harus berupa 1 karakter.")
        self.delimiter = delimiter
        self._encoding = self._detect_encoding()

    def _detect_encoding(self) -> str:
        for enc in _ENCODINGS:
            try:
                with self.file_path.open("r", encoding=enc, newline="") as fh:
                    fh.read(4096)
                return enc
            except UnicodeDecodeError:
                continue
        raise FileReadError(f"Encoding file CSV tidak didukung: {self.file_path.name}")

    def _validate_headers(self, fieldnames: list[str] | None) -> list[str]:
        if not fieldnames:
            raise FileReadError("File CSV kosong atau tidak memiliki header.")
        cleaned = [col.strip() for col in fieldnames]
        if any(not col for col in cleaned):
            raise FileReadError("Header CSV mengandung nama kolom kosong.")
        return cleaned

    def get_columns(self) -> list[str]:
        try:
            with self.file_path.open("r", encoding=self._encoding, newline="") as fh:
                reader = csv.reader(fh, delimiter=self.delimiter)
                header = next(reader, None)
            return self._validate_headers(header)
        except FileReadError:
            raise
        except Exception as exc:
            raise FileReadError(f"Gagal membaca header CSV: {exc}") from exc

    def read_chunks(self, chunksize: int = 1000) -> Iterator[list[dict[str, Any]]]:
        if chunksize < 1:
            raise ValueError("chunksize harus >= 1.")

        try:
            with self.file_path.open("r", encoding=self._encoding, newline="") as fh:
                reader = csv.reader(fh, delimiter=self.delimiter)
                headers = self._validate_headers(next(reader, None))

                batch: list[dict[str, Any]] = []
                for row in reader:
                    # Lewati baris kosong total
                    if not row or all(cell == "" for cell in row):
                        continue

                    record = {
                        headers[idx]: _normalize_cell(row[idx] if idx < len(row) else None)
                        for idx in range(len(headers))
                    }
                    batch.append(record)

                    if len(batch) >= chunksize:
                        yield batch
                        batch = []

                if batch:
                    yield batch
        except FileReadError:
            raise
        except Exception as exc:
            raise FileReadError(f"Gagal membaca data CSV: {exc}") from exc
