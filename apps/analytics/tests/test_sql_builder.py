
from django.test import SimpleTestCase

from apps.analytics.services.definition_validator import (
    DataMartValidationError,
)
from apps.analytics.services.sql_builder import (
    build_data_mart_select,
)


class AnalyticalSQLBuilderTests(SimpleTestCase):

    def setUp(self):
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
            {
                "key": "quantity",
                "type": "integer",
                "nullable": False,
            },
        ]

        self.definition = {
            "dimensions": ["product"],
            "measures": [
                {
                    "column": "amount",
                    "op": "sum",
                    "alias": "total_amount",
                }
            ],
        }

        self.physical_columns = {
            "product": "col_product",
            "amount": "col_amount",
            "quantity": "col_quantity",
        }

        self.source_table = "dataset_test_v1"

    def build(self):
        return build_data_mart_select(
            self.definition,
            self.columns,
            source_table=self.source_table,
            physical_columns=self.physical_columns,
        )

    def assert_invalid(self, code):
        with self.assertRaises(
            DataMartValidationError
        ) as context:
            self.build()

        self.assertEqual(
            context.exception.code,
            code,
        )

    def test_grouped_sum(self):
        result = self.build()

        self.assertEqual(
            result["sql"],
            'SELECT "col_product" AS "_uds_d0", '
            'SUM("col_amount") AS "_uds_m0" '
            'FROM "validated"."dataset_test_v1" '
            'GROUP BY "col_product"',
        )

        self.assertEqual(
            result["dimension_mapping"],
            {"product": "_uds_d0"},
        )

        self.assertEqual(
            result["measure_mapping"],
            {
                "total_amount": {
                    "op": "sum",
                    "value_column": "_uds_m0",
                }
            },
        )

    def test_average_preserves_sum_and_count(self):
        self.definition["measures"][0].update({
            "op": "avg",
            "alias": "average_amount",
        })

        result = self.build()

        self.assertIn(
            'SUM("col_amount") AS "_uds_m0_sum"',
            result["sql"],
        )

        self.assertIn(
            'COUNT("col_amount") AS "_uds_m0_count"',
            result["sql"],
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

    def test_global_aggregation(self):
        self.definition["dimensions"] = []

        result = self.build()

        self.assertEqual(
            result["sql"],
            'SELECT SUM("col_amount") AS "_uds_m0" '
            'FROM "validated"."dataset_test_v1"',
        )

        self.assertEqual(
            result["dimension_mapping"],
            {},
        )

    def test_multiple_aggregation_operations(self):
        self.definition["measures"] = [
            {
                "column": "amount",
                "op": "sum",
                "alias": "total",
            },
            {
                "column": "amount",
                "op": "count",
                "alias": "amount_count",
            },
            {
                "column": "quantity",
                "op": "min",
                "alias": "minimum",
            },
            {
                "column": "quantity",
                "op": "max",
                "alias": "maximum",
            },
        ]

        result = self.build()

        self.assertIn(
            'SUM("col_amount") AS "_uds_m0"',
            result["sql"],
        )

        self.assertIn(
            'COUNT("col_amount") AS "_uds_m1"',
            result["sql"],
        )

        self.assertIn(
            'MIN("col_quantity") AS "_uds_m2"',
            result["sql"],
        )

        self.assertIn(
            'MAX("col_quantity") AS "_uds_m3"',
            result["sql"],
        )

        self.assertEqual(
            len(result["measure_mapping"]),
            4,
        )

    def test_unsafe_source_table_rejected(self):
        invalid_names = [
            "",
            "raw.sales",
            "sales;DROP TABLE users",
            'sales"table',
            "a" * 64,
            "sales\n",
        ]

        for name in invalid_names:
            with self.subTest(name=name):
                self.source_table = name

                self.assert_invalid(
                    "INVALID_PHYSICAL_IDENTIFIER"
                )

    def test_missing_physical_column_rejected(self):
        self.physical_columns.pop("amount")

        self.assert_invalid(
            "INVALID_COLUMN_MAPPING"
        )

    def test_unsafe_physical_column_rejected(self):
        self.physical_columns["amount"] = (
            'amount");DROP TABLE users;'
        )

        self.assert_invalid(
            "INVALID_PHYSICAL_IDENTIFIER"
        )

    def test_duplicate_physical_mapping_rejected(self):
        self.physical_columns["amount"] = (
            self.physical_columns["product"]
        )

        self.assert_invalid(
            "INVALID_COLUMN_MAPPING"
        )

    def test_invalid_definition_rejected(self):
        self.definition["measures"][0]["op"] = (
            "unsupported"
        )

        self.assert_invalid(
            "INVALID_OPERATION"
        )

    def test_logical_names_not_interpolated_into_sql(self):
        logical_name = "Product Name / Category"

        self.columns[0]["key"] = logical_name

        self.definition["dimensions"] = [
            logical_name
        ]

        self.physical_columns[logical_name] = (
            self.physical_columns.pop("product")
        )

        result = self.build()

        self.assertNotIn(
            logical_name,
            result["sql"],
        )

        self.assertNotIn(
            "total_amount",
            result["sql"],
        )

        self.assertEqual(
            result["dimension_mapping"],
            {logical_name: "_uds_d0"},
        )
