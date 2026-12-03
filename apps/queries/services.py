from apps.datasets.models import (
    ValidatedDatasetRow,
    DatasetColumn
)
from decimal import Decimal, InvalidOperation
import json 
from decimal import Decimal

def get_dataset_rows(version_id):
    rows = ValidatedDatasetRow.objects.filter(
        version_id=version_id
    ).order_by("row_number")

    return [item.data for item in rows]


def calculate_sum(version_id, column):
    """
    Menghitung total nilai menggunakan Decimal.
    """
    rows = get_dataset_rows(version_id)
    total = Decimal("0")

    for row in rows:
        value = row.get(column)

        if value is not None:
            try:
                total += Decimal(str(value))
            except (InvalidOperation, ValueError):
                raise ValueError(
                    f"Nilai tidak valid pada kolom '{column}': {value}"
                )

    return total
    
def calculate_count(version_id):
    """
    Menghitung jumlah baris data yang sudah lolos validasi.
    """
    return ValidatedDatasetRow.objects.filter(
        version_id=version_id
    ).count()

def calculate_avg(version_id, column):
    """
    Menghitung rata-rata nilai menggunakan Decimal.
    """
    rows = get_dataset_rows(version_id)

    values = []

    for row in rows:
        value = row.get(column)

        if value is not None:
            try:
                values.append(Decimal(str(value)))
            except (InvalidOperation, ValueError):
                raise ValueError(
                    f"Nilai tidak valid pada kolom '{column}': {value}"
                )

    if not values:
        return Decimal("0")

    return sum(values) / Decimal(len(values))

def calculate_max(version_id, column):
    """
    Mengambil nilai terbesar dari kolom tertentu.
    """
    rows = get_dataset_rows(version_id)

    values = []

    for row in rows:
        value = row.get(column)

        if value is not None:
            values.append(float(value))

    if not values:
        return None

def calculate_max(version_id, column):
    """
    Mengambil nilai terbesar menggunakan Decimal.
    """
    rows = get_dataset_rows(version_id)

    values = []

    for row in rows:
        value = row.get(column)

        if value is not None:
            try:
                values.append(Decimal(str(value)))
            except (InvalidOperation, ValueError):
                raise ValueError(
                    f"Nilai tidak valid pada kolom '{column}': {value}"
                )

    if not values:
        return None

    return max(values)
    return max(values)  

def calculate_min(version_id, column):
    """
    Mengambil nilai terkecil menggunakan Decimal.
    """
    rows = get_dataset_rows(version_id)

    values = []

    for row in rows:
        value = row.get(column)

        if value is not None:
            try:
                values.append(Decimal(str(value)))
            except (InvalidOperation, ValueError):
                raise ValueError(
                    f"Nilai tidak valid pada kolom '{column}': {value}"
                )

    if not values:
        return None

    return min(values)

def filter_dataset(version_id, column, operator, value):
    rows = get_dataset_rows(version_id)

    metadata = get_column_metadata(version_id, column)
    column_type = metadata["type"]

    if operator not in ["=", "!=", ">", "<", ">=", "<="]:
        raise ValueError("Operator filter tidak valid.")

    filtered_rows = []

    for row in rows:
        row_value = row.get(column)

        if row_value is None:
            continue

        try:
            if column_type in ["integer", "decimal"]:
                left = Decimal(str(row_value))
                right = Decimal(str(value))
            else:
                left = str(row_value).strip().lower()
                right = str(value).strip().lower()

        except (InvalidOperation, ValueError, TypeError):
            raise ValueError(
                f"Nilai filter tidak valid untuk kolom '{column}'."
            )

        if operator == "=":
            matched = left == right
        elif operator == "!=":
            matched = left != right
        elif operator == ">":
            matched = left > right
        elif operator == "<":
            matched = left < right
        elif operator == ">=":
            matched = left >= right
        else:
            matched = left <= right

        if matched:
            filtered_rows.append(row)

    return filtered_rows

def group_by_sum(version_id, group_column, sum_column):
    """
    Mengelompokkan data dan menjumlahkan nilai menggunakan Decimal.
    """
    rows = get_dataset_rows(version_id)

    result = {}

    for row in rows:
        group_value = row.get(group_column)
        sum_value = row.get(sum_column)

        if group_value is None or sum_value is None:
            continue

        try:
            decimal_value = Decimal(str(sum_value))
        except (InvalidOperation, ValueError):
            raise ValueError(
                f"Nilai tidak valid pada kolom '{sum_column}': {sum_value}"
            )

        result[group_value] = (
            result.get(group_value, Decimal("0")) + decimal_value
        )

    return result

def group_by_count(version_id, group_column):
    """
    Menghitung jumlah baris berdasarkan kelompok tertentu.
    """
    rows = get_dataset_rows(version_id)

    result = {}

    for row in rows:
        group_value = row.get(group_column)

        if group_value is None:
            continue

        result[group_value] = result.get(group_value, 0) + 1

    return result

def order_dataset(version_id, column, direction="asc"):
    rows = get_dataset_rows(version_id)

    metadata = get_column_metadata(version_id, column)
    column_type = metadata["type"]

    if direction not in ["asc", "desc"]:
        raise ValueError("Direction harus asc atau desc.")

    def sort_value(row):
        value = row.get(column)

        if value is None:
            return (1, None)

        if column_type in ["integer", "decimal"]:
            try:
                return (0, Decimal(str(value)))
            except (InvalidOperation, ValueError):
                raise ValueError(
                    f"Nilai tidak valid pada kolom '{column}'."
                )

        return (0, str(value).strip().lower())

    return sorted(
        rows,
        key=sort_value,
        reverse=(direction == "desc")
    )

def execute_query(
    version_id,
    group_column=None,
    sum_column=None,
    filter_column=None,
    filter_operator=None,
    filter_value=None,
    order_direction="asc"
):
    """
    Menjalankan query analisis dataset:
    Validasi -> Filter -> Group By -> Sum -> Order By.
    """

    # 1. VALIDASI METADATA
    query_columns = [
        column
        for column in [
            group_column,
            sum_column,
            filter_column
        ]
        if column is not None
    ]

    validate_query_columns(version_id, query_columns)

    # 2. VALIDASI OPERASI
    if group_column:
        validate_column_operation(
            version_id, group_column, "group_by"
        )

    if sum_column:
        validate_column_operation(
            version_id, sum_column, "sum"
        )

    if filter_column:
        validate_column_operation(
            version_id, filter_column, "filter"
        )

    # 3. AMBIL DATA
    rows = get_dataset_rows(version_id)

    # 4. WHERE / FILTER
    if filter_column is not None:
        filtered_rows = []

        if filter_operator not in ["=", "!=", ">", "<", ">=", "<="]:
            raise ValueError("Operator filter tidak valid.")

        metadata = get_column_metadata(version_id, filter_column)
        column_type = metadata["type"]

        for row in rows:
            row_value = row.get(filter_column)

            if row_value is None:
                continue

            try:
                if column_type in ["integer", "decimal"]:
                    left = Decimal(str(row_value))
                    right = Decimal(str(filter_value))
                else:
                    left = str(row_value).strip().lower()
                    right = str(filter_value).strip().lower()

            except (InvalidOperation, ValueError, TypeError):
                raise ValueError(
                    f"Nilai filter tidak valid untuk kolom '{filter_column}'."
                )

            if filter_operator == "=":
                matched = left == right
            elif filter_operator == "!=":
                matched = left != right
            elif filter_operator == ">":
                matched = left > right
            elif filter_operator == "<":
                matched = left < right
            elif filter_operator == ">=":
                matched = left >= right
            else:
                matched = left <= right

            if matched:
                filtered_rows.append(row)

        rows = filtered_rows

    # 5. GROUP BY + SUM
    if group_column and sum_column:
        grouped = {}

        for row in rows:
            group_value = row.get(group_column)
            sum_value = row.get(sum_column)

            if group_value is None or sum_value is None:
                continue

            try:
                decimal_value = Decimal(str(sum_value))
            except (InvalidOperation, ValueError):
                raise ValueError(
                    f"Nilai tidak valid pada kolom '{sum_column}': {sum_value}"
                )

            grouped[group_value] = (
                grouped.get(group_value, Decimal("0")) + decimal_value
            )

        result = [
            {
                group_column: key,
                f"total_{sum_column}": value
            }
            for key, value in grouped.items()
        ]

    else:
        result = rows

    # 6. ORDER BY
    if group_column and sum_column:
        sort_column = f"total_{sum_column}"

        if order_direction not in ["asc", "desc"]:
            raise ValueError("Direction harus asc atau desc.")

        result.sort(
            key=lambda item: item[sort_column],
            reverse=(order_direction == "desc")
        )

    return result

def validate_query_columns(version_id, columns):
    """
    Memastikan seluruh kolom query terdaftar
    pada metadata dataset.
    """

    available_columns = set(
        DatasetColumn.objects.filter(
            version_id=version_id
        ).values_list("key", flat=True)
    )

    invalid_columns = [
        column
        for column in columns
        if column not in available_columns
    ]

    if invalid_columns:
        raise ValueError(
            f"Kolom tidak ditemukan: {invalid_columns}"
        )

    return True

def get_column_metadata(version_id, column):
    """
    Mengambil metadata tipe data suatu kolom.
    """

    metadata = DatasetColumn.objects.filter(
        version_id=version_id,
        key=column
    ).first()

    if metadata is None:
        raise ValueError(
            f"Metadata kolom '{column}' tidak ditemukan."
        )

    return {
        "key": metadata.key,
        "type": metadata.type,
        "nullable": metadata.nullable
    }

def validate_column_operation(version_id, column, operation):
    """
    Memvalidasi apakah operasi diperbolehkan
    berdasarkan tipe data kolom.
    """

    metadata = get_column_metadata(version_id, column)
    column_type = metadata["type"]

    allowed_operations = {
        "string": ["filter", "group_by", "count"],
        "integer": ["filter", "group_by", "count", "sum", "avg", "min", "max"],
        "decimal": ["filter", "group_by", "count", "sum", "avg", "min", "max"],
        "boolean": ["filter", "group_by", "count"],
        "date": ["filter", "group_by", "count", "min", "max"],
        "datetime": ["filter", "group_by", "count", "min", "max"],
    }

    if operation not in allowed_operations.get(column_type, []):
        raise ValueError(
            f"Operasi '{operation}' tidak diperbolehkan "
            f"untuk kolom '{column}' bertipe '{column_type}'."
        )

    return True

def serialize_query_result(data):
    """
    Mengubah Decimal menjadi string agar dapat diserialisasi ke JSON.
    """
    if isinstance(data, Decimal):
        return str(data)

    if isinstance(data, dict):
        return {
            key: serialize_query_result(value)
            for key, value in data.items()
        }

    if isinstance(data, list):
        return [
            serialize_query_result(item)
            for item in data
        ]

    return data