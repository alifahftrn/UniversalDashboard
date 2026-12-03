
import uuid
from decimal import Decimal
from unittest import skipUnless

from django.db import connection
from django.test import TestCase

from apps.analytics.services.sql_builder import (
    build_data_mart_select,
)


@skipUnless(
    connection.vendor == "postgresql",
    "Aggregation tests require PostgreSQL.",
)
class PostgreSQLAggregationTests(TestCase):

    def setUp(self):
        self.source_table = (
            f"test_analytics_{uuid.uuid4().hex}"
        )

        self.qualified_table = (
            f'"validated"."{self.source_table}"'
        )

        self.columns = [
            {
                "key": "product",
                "type": "string",
                "nullable": True,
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
                {
                    "column": "amount",
                    "op": "count",
                    "alias": "amount_count",
                },
            ],
        }

        with connection.cursor() as cursor:
            cursor.execute(
                f"CREATE TABLE {self.qualified_table} ("
                '"col_product" TEXT, '
                '"col_amount" NUMERIC(20, 2)'
                ")"
            )

            cursor.executemany(
                f"INSERT INTO {self.qualified_table} "
                '("col_product", "col_amount") '
                "VALUES (%s, %s)",
                [
                    ("A", Decimal("500000.10")),
                    ("A", Decimal("199999.90")),
                    ("A", None),
                    ("B", Decimal("800000.00")),
                    (None, None),
                ],
            )

    def build(self):
        return build_data_mart_select(
            self.definition,
            self.columns,
            source_table=self.source_table,
            physical_columns=self.physical_columns,
        )

    def execute_aggregation(self):
        result = self.build()

        with connection.cursor() as cursor:
            cursor.execute(result["sql"])
            return cursor.fetchall()

    def clear_source(self):
        with connection.cursor() as cursor:
            cursor.execute(
                f"DELETE FROM {self.qualified_table}"
            )

    def test_grouped_sum_and_count(self):
        rows = {
            product: (total, count)
            for product, total, count
            in self.execute_aggregation()
        }

        self.assertEqual(
            rows["A"],
            (Decimal("700000.00"), 2),
        )

        self.assertEqual(
            rows["B"],
            (Decimal("800000.00"), 1),
        )

        self.assertEqual(len(rows), 3)

    def test_average_components_and_weighted_average(self):
        self.definition["measures"] = [
            {
                "column": "amount",
                "op": "avg",
                "alias": "average_amount",
            }
        ]

        rows = {
            product: (total, count)
            for product, total, count
            in self.execute_aggregation()
        }

        self.assertEqual(
            rows["A"],
            (Decimal("700000.00"), 2),
        )

        self.assertEqual(
            rows["B"],
            (Decimal("800000.00"), 1),
        )

        result = self.build()

        with connection.cursor() as cursor:
            cursor.execute(
                'SELECT SUM("_uds_m0_sum") / '
                'NULLIF(SUM("_uds_m0_count"), 0) '
                f'FROM ({result["sql"]}) AS aggregated'
            )

            average = cursor.fetchone()[0]

        self.assertEqual(
            average,
            Decimal("500000.00"),
        )

    def test_null_dimension_and_null_measure(self):
        rows = {
            product: (total, count)
            for product, total, count
            in self.execute_aggregation()
        }

        self.assertIn(None, rows)

        self.assertEqual(
            rows[None],
            (None, 0),
        )

    def test_minimum_and_maximum(self):
        self.definition["measures"] = [
            {
                "column": "amount",
                "op": "min",
                "alias": "minimum_amount",
            },
            {
                "column": "amount",
                "op": "max",
                "alias": "maximum_amount",
            },
        ]

        rows = {
            product: (minimum, maximum)
            for product, minimum, maximum
            in self.execute_aggregation()
        }

        self.assertEqual(
            rows["A"],
            (
                Decimal("199999.90"),
                Decimal("500000.10"),
            ),
        )

        self.assertEqual(
            rows["B"],
            (
                Decimal("800000.00"),
                Decimal("800000.00"),
            ),
        )

        self.assertEqual(
            rows[None],
            (None, None),
        )

    def test_global_aggregation(self):
        self.definition["dimensions"] = []

        self.assertEqual(
            self.execute_aggregation(),
            [(Decimal("1500000.00"), 3)],
        )

    def test_empty_dataset_global_aggregation(self):
        self.clear_source()

        self.definition["dimensions"] = []

        self.assertEqual(
            self.execute_aggregation(),
            [(None, 0)],
        )

    def test_empty_dataset_grouped_aggregation(self):
        self.clear_source()

        self.assertEqual(
            self.execute_aggregation(),
            [],
        )

    def test_decimal_precision_preserved(self):
        with connection.cursor() as cursor:
            cursor.executemany(
                f"INSERT INTO {self.qualified_table} "
                '("col_product", "col_amount") '
                "VALUES (%s, %s)",
                [
                    ("C", Decimal("0.10")),
                    ("C", Decimal("0.20")),
                ],
            )

        rows = {
            product: (total, count)
            for product, total, count
            in self.execute_aggregation()
        }

        self.assertIsInstance(
            rows["C"][0],
            Decimal,
        )

        self.assertEqual(
            rows["C"],
            (Decimal("0.30"), 2),
        )
