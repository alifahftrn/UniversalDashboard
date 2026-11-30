"""
ExcelReader — pembaca file Excel (.xlsx) berbasis openpyxl dalam mode read_only.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterator

import openpyxl

from .base import BaseFileReader, FileReadError


class ExcelReader(BaseFileReader):
    """Reader streaming untuk file Excel (.xlsx)."""

    def __init__(self, file_path: str | Path, sheet_name: str = "") -> None:
        super().__init__(file_path)
        self.sheet_name = sheet_name.strip()

    def _open_workbook(self) -> openpyxl.Workbook:
        try:
            return openpyxl.load_workbook(
                filename=self.file_path,
                read_only=True,
                data_only=True,
            )
        except Exception as exc:
            raise FileReadError(f"Gagal membuka file Excel: {exc}") from exc

    def _get_worksheet(self, wb: openpyxl.Workbook):
        if self.sheet_name:
            if self.sheet_name not in wb.sheetnames:
                raise FileReadError(
                    f"Sheet '{self.sheet_name}' tidak ditemukan. "
                    f"Sheet tersedia: {', '.join(wb.sheetnames)}."
                )
            return wb[self.sheet_name]
        return wb.active

    def _validate_headers(self, header_row: tuple[Any, ...] | None) -> list[str]:
        if not header_row:
            raise FileReadError("Sheet Excel kosong atau tidak memiliki header.")
        cleaned = [str(col).strip() if col is not None else "" for col in header_row]
        while cleaned and cleaned[-1] == "":
            cleaned.pop()
        if not cleaned or any(not col for col in cleaned):
            raise FileReadError("Header Excel kosong atau mengandung kolom tanpa nama.")
        return cleaned

    def get_sheet_names(self) -> list[str]:
        wb = self._open_workbook()
        try:
            return list(wb.sheetnames)
        finally:
            wb.close()

    def get_columns(self) -> list[str]:
        wb = self._open_workbook()
        try:
            ws = self._get_worksheet(wb)
            rows = ws.iter_rows(values_only=True)
            header_row = next(rows, None)
            return self._validate_headers(header_row)
        finally:
            wb.close()

    def read_chunks(self, chunksize: int = 1000) -> Iterator[list[dict[str, Any]]]:
        if chunksize < 1:
            raise ValueError("chunksize harus >= 1.")

        wb = self._open_workbook()
        try:
            ws = self._get_worksheet(wb)
            rows = ws.iter_rows(values_only=True)
            headers = self._validate_headers(next(rows, None))

            batch: list[dict[str, Any]] = []
            for row in rows:
                if not row or all(cell is None or cell == "" for cell in row[:len(headers)]):
                    continue

                record = {
                    headers[idx]: (
                        None
                        if idx >= len(row) or row[idx] == ""
                        else row[idx]
                    )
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
            raise FileReadError(f"Gagal membaca data Excel: {exc}") from exc
        finally:
            wb.close()
