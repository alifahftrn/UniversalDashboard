import tempfile
import unittest
from pathlib import Path

import openpyxl
from django.conf import settings

from apps.extraction.services.file_readers import CSVReader, ExcelReader, FileReadError


class FileReadersTests(unittest.TestCase):
    def test_csv_reader_with_raw_demo_fixture(self):
        fixture_path = Path(settings.BASE_DIR) / "tests" / "fixtures" / "raw_demo.csv"
        reader = CSVReader(fixture_path)

        self.assertEqual(reader.get_columns(), ["vendor", "amount"])

        chunks = list(reader.read_chunks(chunksize=2))
        self.assertEqual(len(chunks), 3)  # 5 rows -> chunks of 2, 2, 1
        rows = [row for chunk in chunks for row in chunk]
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0], {"vendor": "A", "amount": "500000.00"})
        self.assertEqual(rows[3], {"vendor": "C", "amount": "INVALID"})
        self.assertEqual(rows[4], {"vendor": None, "amount": "250000.00"})

    def test_excel_reader_streaming_chunks(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            xlsx_path = Path(tmpdir) / "sample.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Sales"
            ws.append(["vendor", "amount"])
            ws.append(["A", 500000])
            ws.append(["B", 600000])
            ws.append([None, 250000])
            wb.save(xlsx_path)
            wb.close()

            reader = ExcelReader(xlsx_path, sheet_name="Sales")
            self.assertEqual(reader.get_sheet_names(), ["Sales"])
            self.assertEqual(reader.get_columns(), ["vendor", "amount"])

            chunks = list(reader.read_chunks(chunksize=2))
            self.assertEqual(len(chunks), 2)
            rows = [row for chunk in chunks for row in chunk]
            self.assertEqual(rows, [
                {"vendor": "A", "amount": 500000},
                {"vendor": "B", "amount": 600000},
                {"vendor": None, "amount": 250000},
            ])

    def test_missing_file_raises_file_read_error(self):
        with self.assertRaises(FileReadError):
            CSVReader("tidak_ada_file.csv")
