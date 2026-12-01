
from copy import deepcopy

from django.test import SimpleTestCase

from apps.analytics.services.definition_validator import (
    DataMartValidationError,
    validate_data_mart_definition,
)


class DataMartDefinitionValidatorTests(SimpleTestCase):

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
                "nullable": False,
            },
            {
                "key": "quantity",
                "type": "integer",
                "nullable": False,
            },
            {
                "key": "sale_date",
                "type": "date",
                "nullable": False,
            },
            {
                "key": "is_active",
                "type": "boolean",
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

    def assert_invalid(self, code):
        with self.assertRaises(
            DataMartValidationError
        ) as context:
            validate_data_mart_definition(
                self.definition,
                self.columns,
            )

        self.assertEqual(
            context.exception.code,
            code,
        )

    def test_valid_definition(self):
        original = deepcopy(self.definition)

        result = validate_data_mart_definition(
            self.definition,
            self.columns,
        )

        self.assertEqual(result, original)
        self.assertEqual(self.definition, original)
        self.assertIsNot(result, self.definition)

    def test_definition_without_dimensions(self):
        self.definition["dimensions"] = []

        result = validate_data_mart_definition(
            self.definition,
            self.columns,
        )

        self.assertEqual(
            result["dimensions"],
            [],
        )

    def test_invalid_definition_structure(self):
        self.definition["physical_table"] = "raw.sales"

        self.assert_invalid(
            "INVALID_DEFINITION"
        )

    def test_unknown_dimension(self):
        self.definition["dimensions"] = [
            "unknown_column"
        ]

        self.assert_invalid("INVALID_COLUMN")

    def test_duplicate_dimension(self):
        self.definition["dimensions"] = [
            "product",
            "product",
        ]

        self.assert_invalid(
            "DUPLICATE_DIMENSION"
        )

    def test_unknown_measure_column(self):
        self.definition["measures"][0]["column"] = (
            "unknown_column"
        )

        self.assert_invalid("INVALID_COLUMN")

    def test_unsupported_operation(self):
        self.definition["measures"][0]["op"] = (
            "unsupported"
        )

        self.assert_invalid(
            "INVALID_OPERATION"
        )

    def test_invalid_aggregation_type(self):
        cases = [
            ("product", "sum"),
            ("product", "avg"),
            ("sale_date", "sum"),
            ("is_active", "min"),
        ]

        for column, operation in cases:
            with self.subTest(
                column=column,
                operation=operation,
            ):
                self.definition["measures"][0].update({
                    "column": column,
                    "op": operation,
                })

                self.assert_invalid(
                    "INVALID_AGGREGATION_TYPE"
                )

    def test_supported_aggregations(self):
        cases = [
            ("amount", "sum"),
            ("amount", "avg"),
            ("quantity", "max"),
            ("sale_date", "min"),
            ("product", "count"),
            ("is_active", "count"),
        ]

        for column, operation in cases:
            with self.subTest(
                column=column,
                operation=operation,
            ):
                self.definition["measures"][0].update({
                    "column": column,
                    "op": operation,
                })

                result = validate_data_mart_definition(
                    self.definition,
                    self.columns,
                )

                self.assertEqual(
                    result["measures"][0]["op"],
                    operation,
                )

    def test_invalid_alias(self):
        aliases = [
            "",
            "total amount",
            "123total",
            "_uds_internal",
            "a" * 64,
            "total;DROP TABLE",
        ]

        for alias in aliases:
            with self.subTest(alias=alias):
                self.definition["measures"][0][
                    "alias"
                ] = alias

                self.assert_invalid(
                    "INVALID_ALIAS"
                )

    def test_duplicate_measure_alias(self):
        self.definition["measures"].append({
            "column": "quantity",
            "op": "sum",
            "alias": "TOTAL_AMOUNT",
        })

        self.assert_invalid(
            "DUPLICATE_ALIAS"
        )

    def test_alias_conflicts_with_dimension(self):
        self.definition["measures"][0]["alias"] = (
            "product"
        )

        self.assert_invalid(
            "DUPLICATE_ALIAS"
        )

    def test_empty_measures(self):
        self.definition["measures"] = []

        self.assert_invalid(
            "INVALID_MEASURES"
        )

    def test_duplicate_column_metadata(self):
        self.columns.append(
            self.columns[0].copy()
        )

        self.assert_invalid(
            "INVALID_COLUMNS"
        )

    def test_unsupported_column_type(self):
        self.columns[1]["type"] = "unsupported"

        self.assert_invalid(
            "UNSUPPORTED_COLUMN_TYPE"
        )

    def test_dimension_limit(self):
        self.definition["dimensions"] = [
            "product"
        ] * 11

        self.assert_invalid(
            "DIMENSION_LIMIT_EXCEEDED"
        )

    def test_measure_limit(self):
        self.definition["measures"] = [
            {
                "column": "amount",
                "op": "sum",
                "alias": f"total_{index}",
            }
            for index in range(21)
        ]

        self.assert_invalid(
            "MEASURE_LIMIT_EXCEEDED"
        )
