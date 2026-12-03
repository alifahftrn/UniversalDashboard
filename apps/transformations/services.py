
from decimal import Decimal, InvalidOperation

from django.db import transaction

from apps.datasets.models import (
    RawDatasetRow,
    TransformedDatasetRow,
)


def normalize_vendor(value):
    if value is None:
        return None

    return str(value).strip().upper()


def normalize_amount(value):
    if value is None:
        return None

    try:
        return Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise ValueError(
            f"Nilai amount tidak valid: {value}"
        )


def make_json_serializable(row):
    """
    Mengubah Decimal menjadi string agar bisa disimpan
    ke JSONField PostgreSQL.
    """
    result = {}

    for key, value in row.items():
        if isinstance(value, Decimal):
            result[key] = str(value)
        else:
            result[key] = value

    return result


@transaction.atomic
def transform_raw_rows(version_id):

    raw_rows = RawDatasetRow.objects.filter(
        version_id=version_id
    ).order_by("row_number")

    success_rows = []
    failed_rows = []

    for raw_row in raw_rows:

        row = raw_row.data.copy()

        try:
            if "vendor" in row:
                row["vendor"] = normalize_vendor(
                    row["vendor"]
                )

            if "amount" in row:
                row["amount"] = normalize_amount(
                    row["amount"]
                )

            success_rows.append({
                "row_number": raw_row.row_number,
                "data": make_json_serializable(row)
            })

        except ValueError as error:

            failed_rows.append({
                "row_number": raw_row.row_number,
                "data": raw_row.data.copy(),
                "error": str(error)
            })

    # Hapus hasil transformasi lama untuk versi ini.
    TransformedDatasetRow.objects.filter(
        version_id=version_id
    ).delete()

    # Siapkan data hasil transformasi.
    transformed_rows = [
        TransformedDatasetRow(
            version_id=version_id,
            row_number=item["row_number"],
            data=item["data"]
        )
        for item in success_rows
    ]

    # Simpan hasil transformasi ke PostgreSQL.
    TransformedDatasetRow.objects.bulk_create(
        transformed_rows,
        batch_size=1000
    )

    return {
        "total_rows": len(success_rows) + len(failed_rows),
        "success_count": len(success_rows),
        "failed_count": len(failed_rows),
        "saved_count": len(transformed_rows),
        "success_rows": success_rows,
        "failed_rows": failed_rows
    }