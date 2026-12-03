
import uuid

from django.db import DatabaseError, connection, transaction

from apps.analytics.services.sql_builder import (
    build_data_mart_select,
)


MAX_BUILD_ROWS = 100_000


class DataMartBuildError(RuntimeError):

    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def _new_table_name():
    return f"mart_{uuid.uuid4().hex}"


def build_physical_data_mart(
    definition,
    columns,
    *,
    source_table,
    physical_columns,
    max_rows=MAX_BUILD_ROWS,
):
    if connection.vendor != "postgresql":
        raise DataMartBuildError(
            "UNSUPPORTED_DATABASE",
            "Data Mart requires PostgreSQL.",
        )

    if (
        type(max_rows) is not int
        or not 1 <= max_rows <= MAX_BUILD_ROWS
    ):
        raise DataMartBuildError(
            "INVALID_ROW_LIMIT",
            "Data Mart row limit is invalid.",
        )

    query = build_data_mart_select(
        definition,
        columns,
        source_table=source_table,
        physical_columns=physical_columns,
    )

    table_name = _new_table_name()

    qualified_table = (
        f'"mart"."{table_name}"'
    )

    try:
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(
                    f"CREATE TABLE {qualified_table} AS "
                    f'{query["sql"]} LIMIT %s',
                    [max_rows + 1],
                )

                cursor.execute(
                    f"SELECT COUNT(*) "
                    f"FROM {qualified_table}"
                )

                row_count = cursor.fetchone()[0]

                if row_count > max_rows:
                    raise DataMartBuildError(
                        "MART_ROW_LIMIT_EXCEEDED",
                        "Data Mart exceeds the allowed row limit.",
                    )

    except DatabaseError as exc:
        raise DataMartBuildError(
            "MART_BUILD_FAILED",
            "Unable to build analytical storage.",
        ) from exc

    return {
        "physical_schema": "mart",
        "physical_table": table_name,
        "row_count": row_count,
        "dimension_mapping": query[
            "dimension_mapping"
        ],
        "measure_mapping": query[
            "measure_mapping"
        ],
    }
