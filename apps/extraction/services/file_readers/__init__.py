from __future__ import annotations

from typing import TYPE_CHECKING

from .base import BaseFileReader, FileReadError
from .csv_reader import CSVReader
from .excel_reader import ExcelReader

if TYPE_CHECKING:
    from apps.extraction.models import FileUploadSource


def get_file_reader(file_source: "FileUploadSource") -> BaseFileReader:
    """Bangun file reader yang sesuai untuk object FileUploadSource."""
    file_path = file_source.file.path

    if file_source.file_type == "csv":
        return CSVReader(file_path=file_path, delimiter=file_source.delimiter or ",")
    if file_source.file_type == "excel":
        return ExcelReader(file_path=file_path, sheet_name=file_source.sheet_name or "")

    raise FileReadError(f"Tipe file '{file_source.file_type}' tidak didukung.")


__all__ = [
    "BaseFileReader",
    "CSVReader",
    "ExcelReader",
    "FileReadError",
    "get_file_reader",
]
