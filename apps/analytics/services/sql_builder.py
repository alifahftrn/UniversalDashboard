
import re

from apps.analytics.services.definition_validator import (
    DataMartValidationError,
    validate_data_mart_definition,
)


IDENTIFIER_PATTERN = re.compile(
    r"[a-zA-Z_][a-zA-Z0-9_]{0,62}"
)

SQL_OPERATIONS = {
    "sum": "SUM",
    "count": "COUNT",
    "min": "MIN",
    "max": "MAX",
}


def _quote_identifier(value):
    if (
        not isinstance(value, str)
        or not IDENTIFIER_PATTERN.fullmatch(value)
    ):
        raise DataMartValidationError(
            "INVALID_PHYSICAL_IDENTIFIER",
            "Physical SQL identifier is invalid.",
        )

    return f'"{value}"'


def _validate_physical_columns(
    selected_columns,
    physical_columns,
):
    if not isinstance(physical_columns, dict):
        raise DataMartValidationError(
            "INVALID_COLUMN_MAPPING",
            "Physical column mapping is invalid.",
        )

    result = {}
    used_names = set()

    for column in selected_columns:
        if column not in physical_columns:
            raise DataMartValidationError(
                "INVALID_COLUMN_MAPPING",
                "Physical column mapping is missing.",
            )

        physical_name = physical_columns[column]

        quoted_name = _quote_identifier(
            physical_name
        )

        if physical_name in used_names:
            raise DataMartValidationError(
                "INVALID_COLUMN_MAPPING",
                "Physical column mapping is duplicated.",
            )

        used_names.add(physical_name)
        result[column] = quoted_name

    return result


def build_data_mart_select(
    definition,
    columns,
    *,
    source_table,
    physical_columns,
):
    normalized = validate_data_mart_definition(
        definition,
        columns,
    )

    quoted_table = _quote_identifier(
        source_table
    )

    selected_columns = list(
        dict.fromkeys([
            *normalized["dimensions"],
            *[
                measure["column"]
                for measure in normalized["measures"]
            ],
        ])
    )

    column_map = _validate_physical_columns(
        selected_columns,
        physical_columns,
    )

    select_parts = []
    group_by_parts = []
    dimension_mapping = {}
    measure_mapping = {}

    for index, dimension in enumerate(
        normalized["dimensions"]
    ):
        source_column = column_map[dimension]

        output_name = f"_uds_d{index}"
        quoted_output = _quote_identifier(
            output_name
        )

        select_parts.append(
            f"{source_column} AS {quoted_output}"
        )

        group_by_parts.append(source_column)

        dimension_mapping[dimension] = output_name

    for index, measure in enumerate(
        normalized["measures"]
    ):
        source_column = column_map[
            measure["column"]
        ]

        operation = measure["op"]
        alias = measure["alias"]

        output_name = f"_uds_m{index}"

        if operation == "avg":
            sum_name = f"{output_name}_sum"
            count_name = f"{output_name}_count"

            quoted_sum = _quote_identifier(
                sum_name
            )

            quoted_count = _quote_identifier(
                count_name
            )

            select_parts.append(
                f"SUM({source_column}) "
                f"AS {quoted_sum}"
            )

            select_parts.append(
                f"COUNT({source_column}) "
                f"AS {quoted_count}"
            )

            measure_mapping[alias] = {
                "op": "avg",
                "sum_column": sum_name,
                "count_column": count_name,
            }

        else:
            sql_operation = SQL_OPERATIONS[
                operation
            ]

            quoted_output = _quote_identifier(
                output_name
            )

            select_parts.append(
                f"{sql_operation}({source_column}) "
                f"AS {quoted_output}"
            )

            measure_mapping[alias] = {
                "op": operation,
                "value_column": output_name,
            }

    select_sql = ", ".join(select_parts)

    sql = (
        f'SELECT {select_sql} '
        f'FROM "validated".{quoted_table}'
    )

    if group_by_parts:
        group_by_sql = ", ".join(
            group_by_parts
        )

        sql += f" GROUP BY {group_by_sql}"

    return {
        "sql": sql,
        "dimension_mapping": dimension_mapping,
        "measure_mapping": measure_mapping,
    }
