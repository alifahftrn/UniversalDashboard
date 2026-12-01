
import re


SUPPORTED_OPERATIONS = frozenset({
    "sum",
    "count",
    "min",
    "max",
    "avg",
})

NUMERIC_TYPES = frozenset({
    "integer",
    "decimal",
})

SUPPORTED_TYPES = frozenset({
    "string",
    "integer",
    "decimal",
    "boolean",
    "date",
    "datetime",
})

ORDERED_TYPES = NUMERIC_TYPES | frozenset({
    "date",
    "datetime",
})

MAX_DIMENSIONS = 10
MAX_MEASURES = 20

ALIAS_PATTERN = re.compile(
    r"[a-zA-Z_][a-zA-Z0-9_]{0,62}"
)


class DataMartValidationError(ValueError):

    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def _build_column_map(columns):
    if not isinstance(columns, list) or not columns:
        raise DataMartValidationError(
            "INVALID_COLUMNS",
            "Dataset columns are invalid.",
        )

    column_map = {}

    for column in columns:
        if not isinstance(column, dict):
            raise DataMartValidationError(
                "INVALID_COLUMNS",
                "Dataset column metadata is invalid.",
            )

        key = column.get("key")
        column_type = column.get("type")

        if (
            not isinstance(key, str)
            or not key.strip()
            or not isinstance(column_type, str)
            or key in column_map
        ):
            raise DataMartValidationError(
                "INVALID_COLUMNS",
                "Dataset column metadata is invalid.",
            )

        column_map[key] = column_type

    return column_map


def _get_column_type(column_map, key):
    if (
        not isinstance(key, str)
        or key not in column_map
    ):
        raise DataMartValidationError(
            "INVALID_COLUMN",
            "Selected column does not exist.",
        )

    column_type = column_map[key]

    if column_type not in SUPPORTED_TYPES:
        raise DataMartValidationError(
            "UNSUPPORTED_COLUMN_TYPE",
            "Selected column type is unsupported.",
        )

    return column_type


def _validate_dimensions(dimensions, column_map):
    if not isinstance(dimensions, list):
        raise DataMartValidationError(
            "INVALID_DIMENSIONS",
            "Dimensions must be a list.",
        )

    if len(dimensions) > MAX_DIMENSIONS:
        raise DataMartValidationError(
            "DIMENSION_LIMIT_EXCEEDED",
            "Too many dimensions.",
        )

    result = []
    seen = set()

    for dimension in dimensions:
        _get_column_type(column_map, dimension)

        if dimension in seen:
            raise DataMartValidationError(
                "DUPLICATE_DIMENSION",
                "Dimensions must be unique.",
            )

        seen.add(dimension)
        result.append(dimension)

    return result


def _validate_operation(operation, column_type):
    if (
        not isinstance(operation, str)
        or operation not in SUPPORTED_OPERATIONS
    ):
        raise DataMartValidationError(
            "INVALID_OPERATION",
            "Aggregation operation is unsupported.",
        )

    if (
        operation in {"sum", "avg"}
        and column_type not in NUMERIC_TYPES
    ):
        raise DataMartValidationError(
            "INVALID_AGGREGATION_TYPE",
            "SUM and AVG require numeric columns.",
        )

    if (
        operation in {"min", "max"}
        and column_type not in ORDERED_TYPES
    ):
        raise DataMartValidationError(
            "INVALID_AGGREGATION_TYPE",
            "MIN and MAX require numeric or temporal columns.",
        )


def _validate_alias(alias, used_names):
    if (
        not isinstance(alias, str)
        or not ALIAS_PATTERN.fullmatch(alias)
        or alias.lower().startswith("_uds_")
    ):
        raise DataMartValidationError(
            "INVALID_ALIAS",
            "Measure alias is invalid.",
        )

    normalized_alias = alias.lower()

    if normalized_alias in used_names:
        raise DataMartValidationError(
            "DUPLICATE_ALIAS",
            "Measure aliases must be unique.",
        )

    used_names.add(normalized_alias)


def _validate_measures(measures, dimensions, column_map):
    if not isinstance(measures, list) or not measures:
        raise DataMartValidationError(
            "INVALID_MEASURES",
            "At least one measure is required.",
        )

    if len(measures) > MAX_MEASURES:
        raise DataMartValidationError(
            "MEASURE_LIMIT_EXCEEDED",
            "Too many measures.",
        )

    result = []
    used_names = {
        dimension.lower()
        for dimension in dimensions
    }

    for measure in measures:
        if (
            not isinstance(measure, dict)
            or set(measure) != {"column", "op", "alias"}
        ):
            raise DataMartValidationError(
                "INVALID_MEASURE",
                "Measure definition is invalid.",
            )

        column = measure["column"]
        operation = measure["op"]
        alias = measure["alias"]

        column_type = _get_column_type(
            column_map,
            column,
        )

        _validate_operation(
            operation,
            column_type,
        )

        _validate_alias(
            alias,
            used_names,
        )

        result.append({
            "column": column,
            "op": operation,
            "alias": alias,
        })

    return result


def validate_data_mart_definition(definition, columns):
    if (
        not isinstance(definition, dict)
        or set(definition) != {"dimensions", "measures"}
    ):
        raise DataMartValidationError(
            "INVALID_DEFINITION",
            "Data Mart definition is invalid.",
        )

    column_map = _build_column_map(columns)

    dimensions = _validate_dimensions(
        definition["dimensions"],
        column_map,
    )

    measures = _validate_measures(
        definition["measures"],
        dimensions,
        column_map,
    )

    return {
        "dimensions": dimensions,
        "measures": measures,
    }
