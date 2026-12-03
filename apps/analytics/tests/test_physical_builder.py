
import uuid

from decimal import Decimal
from unittest import skipUnless
from unittest.mock import patch

from django.db import connection
from django.test import TestCase

from apps.analytics.services.physical_builder import (
    DataMartBuildError,
    build_physical_data_mart,
)


@skipUnless(
    connection.vendor == "postgresql",
    "Data Mart tests require PostgreSQL.",
)
class PhysicalDataMartBuilderTests(TestCase):

    def setUp(self):
        self.source_table = (
            f"test_source_{uuid.uuid4().hex}"
        )

        self.qualified_source = (
            f'"validated"."{self.source_table}"'
        )

        self.columns = [
            {
                "key": "product",
                "type": "string",
                "nullable": False,
            },
            {
                "key": "amount",
                "type": "decimal",
                "nullable": True,
            },
        ]

        self.physical_columns = {
            "product": "col_product",
            "amount": "col_amount",
        }

        self.definition = {
            "dimensions": ["product"],
            "measures": [
                {
                    "column": "amount",
                    "op": "sum",
                    "alias": "total_amount",
                },
            ],
        }

        with connection.cursor() as cursor:
            cursor.execute(
                f"CREATE TABLE {self.qualified_source} ("
                '"col_product" TEXT, '
                '"col_amount" NUMERIC(20, 2)'
                ")"
            )

            cursor.executemany(
                f"INSERT INTO {self.qualified_source} "
                "VALUES (%s, %s)",
                [
                    ("A", Decimal("500000.00")),
                    ("A", Decimal("200000.00")),
                    ("B", Decimal("800000.00")),
                    ("B", None),
                ],
            )

    def build(self, **kwargs):
        return build_physical_data_mart(
            self.definition,
            self.columns,
            source_table=self.source_table,
            physical_columns=self.physical_columns,
            **kwargs,
        )

    def table_exists(self, table_name):
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT to_regclass(%s)",
                [f"mart.{table_name}"],
            )

            return cursor.fetchone()[0] is not None

    def read_mart(self, result):
        table_name = result["physical_table"]

        with connection.cursor() as cursor:
            cursor.execute(
                f'SELECT * FROM "mart"."{table_name}" '
                'ORDER BY "_uds_d0"'
            )

            return cursor.fetchall()

    def test_successful_physical_build(self):
        result = self.build()

        self.assertEqual(
            result["physical_schema"],
            "mart",
        )

        self.assertTrue(
            self.table_exists(
                result["physical_table"]
            )
        )

        self.assertEqual(
            result["row_count"],
            2,
        )

        self.assertEqual(
            self.read_mart(result),
            [
                ("A", Decimal("700000.00")),
                ("B", Decimal("800000.00")),
            ],
        )

        self.assertEqual(
            result["dimension_mapping"],
            {"product": "_uds_d0"},
        )

        with connection.cursor() as cursor:
            cursor.execute(
                f"SELECT COUNT(*) "
                f"FROM {self.qualified_source}"
            )

            self.assertEqual(
                cursor.fetchone()[0],
                4,
            )

    def test_average_components_are_stored(self):
        self.definition["measures"] = [
            {
                "column": "amount",
                "op": "avg",
                "alias": "average_amount",
            },
        ]

        result = self.build()

        self.assertEqual(
            self.read_mart(result),
            [
                ("A", Decimal("700000.00"), 2),
                ("B", Decimal("800000.00"), 1),
            ],
        )

        self.assertEqual(
            result["measure_mapping"],
            {
                "average_amount": {
                    "op": "avg",
                    "sum_column": "_uds_m0_sum",
                    "count_column": "_uds_m0_count",
                }
            },
        )

    def test_rebuild_preserves_previous_table(self):
        first_result = self.build()

        with connection.cursor() as cursor:
            cursor.execute(
                f"INSERT INTO {self.qualified_source} "
                "VALUES (%s, %s)",
                ["A", Decimal("100000.00")],
            )

        second_result = self.build()

        self.assertNotEqual(
            first_result["physical_table"],
            second_result["physical_table"],
        )

        self.assertEqual(
            self.read_mart(first_result),
            [
                ("A", Decimal("700000.00")),
                ("B", Decimal("800000.00")),
            ],
        )

        self.assertEqual(
            self.read_mart(second_result),
            [
                ("A", Decimal("800000.00")),
                ("B", Decimal("800000.00")),
            ],
        )

    def test_empty_dataset_creates_empty_mart(self):
        with connection.cursor() as cursor:
            cursor.execute(
                f"DELETE FROM {self.qualified_source}"
            )

        result = self.build()

        self.assertTrue(
            self.table_exists(
                result["physical_table"]
            )
        )

        self.assertEqual(
            result["row_count"],
            0,
        )

        self.assertEqual(
            self.read_mart(result),
            [],
        )

    def test_row_limit_failure_rolls_back_table(self):
        previous_result = self.build()

        table_name = (
            f"mart_{uuid.uuid4().hex}"
        )

        with patch(
            "apps.analytics.services.physical_builder._new_table_name",
            return_value=table_name,
        ):
            with self.assertRaises(
                DataMartBuildError
            ) as context:
                self.build(max_rows=1)

        self.assertEqual(
            context.exception.code,
            "MART_ROW_LIMIT_EXCEEDED",
        )

        self.assertFalse(
            self.table_exists(table_name)
        )

        self.assertTrue(
            self.table_exists(
                previous_result["physical_table"]
            )
        )

        self.assertEqual(
            len(self.read_mart(previous_result)),
            2,
        )

    def test_missing_source_rolls_back_build(self):
        table_name = (
            f"mart_{uuid.uuid4().hex}"
        )

        self.source_table = (
            f"missing_{uuid.uuid4().hex}"
        )

        with patch(
            "apps.analytics.services.physical_builder._new_table_name",
            return_value=table_name,
        ):
            with self.assertRaises(
                DataMartBuildError
            ) as context:
                self.build()

        self.assertEqual(
            context.exception.code,
            "MART_BUILD_FAILED",
        )

        self.assertFalse(
            self.table_exists(table_name)
        )

    def test_table_name_collision_does_not_overwrite(self):
        previous_result = self.build()

        original_rows = self.read_mart(
            previous_result
        )

        with patch(
            "apps.analytics.services.physical_builder._new_table_name",
            return_value=previous_result[
                "physical_table"
            ],
        ):
            with self.assertRaises(
                DataMartBuildError
            ) as context:
                self.build()

        self.assertEqual(
            context.exception.code,
            "MART_BUILD_FAILED",
        )

        self.assertEqual(
            self.read_mart(previous_result),
            original_rows,
        )

    def test_invalid_row_limit_rejected(self):
        for value in (
            0,
            -1,
            True,
            "100",
            100_001,
        ):
            with self.subTest(value=value):
                with self.assertRaises(
                    DataMartBuildError
                ) as context:
                    self.build(max_rows=value)

                self.assertEqual(
                    context.exception.code,
                    "INVALID_ROW_LIMIT",
                )
