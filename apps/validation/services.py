
from decimal import Decimal, InvalidOperation

from django.db import transaction

from apps.datasets.models import (
    TransformedDatasetRow,
    ValidatedDatasetRow,
    QuarantinedDatasetRow,
)


def validate_row(row):
    """
    Memvalidasi satu baris data hasil transformasi.
    """

    errors = []

    # Validasi vendor
    vendor = row.get("vendor")

    if vendor is None or str(vendor).strip() == "":
        errors.append("Vendor tidak boleh kosong.")

    # Validasi amount
    amount = row.get("amount")

    if amount is None:
        errors.append("Amount tidak boleh kosong.")

    else:
        try:
            amount = Decimal(str(amount))

            if not amount.is_finite():
                errors.append("Amount harus berupa angka yang valid.")

            elif amount < 0:
                errors.append("Amount tidak boleh negatif.")

        except (InvalidOperation, ValueError):
            errors.append("Amount harus berupa angka.")

    return {
        "is_valid": len(errors) == 0,
        "errors": errors
    }


@transaction.atomic
def validate_transformed_rows(version_id):
    """
    Memvalidasi seluruh data staging.

    Data valid disimpan ke:
    validated.dataset_rows

    Data tidak valid disimpan ke:
    quarantine.dataset_rows
    """

    transformed_rows = TransformedDatasetRow.objects.filter(
        version_id=version_id
    ).order_by("row_number")

    valid_rows = []
    invalid_rows = []

    # =====================================
    # 1. PROSES VALIDASI
    # =====================================

    for item in transformed_rows:

        result = validate_row(item.data)

        if result["is_valid"]:

            valid_rows.append({
                "row_number": item.row_number,
                "data": item.data
            })

        else:

            invalid_rows.append({
                "row_number": item.row_number,
                "data": item.data,
                "errors": result["errors"]
            })

    # =====================================
    # 2. HAPUS HASIL VALIDASI SEBELUMNYA
    # =====================================

    ValidatedDatasetRow.objects.filter(
        version_id=version_id
    ).delete()

    QuarantinedDatasetRow.objects.filter(
        version_id=version_id
    ).delete()

    # =====================================
    # 3. SIAPKAN DATA VALID
    # =====================================

    validated_objects = [
        ValidatedDatasetRow(
            version_id=version_id,
            row_number=item["row_number"],
            data=item["data"]
        )
        for item in valid_rows
    ]

    # =====================================
    # 4. SIAPKAN DATA QUARANTINE
    # =====================================

    quarantine_objects = [
        QuarantinedDatasetRow(
            version_id=version_id,
            row_number=item["row_number"],
            data=item["data"],
            errors=item["errors"]
        )
        for item in invalid_rows
    ]

    # =====================================
    # 5. SIMPAN DATA VALID
    # =====================================

    ValidatedDatasetRow.objects.bulk_create(
        validated_objects,
        batch_size=1000
    )

    # =====================================
    # 6. SIMPAN DATA GAGAL
    # =====================================

    QuarantinedDatasetRow.objects.bulk_create(
        quarantine_objects,
        batch_size=1000
    )

    # =====================================
    # 7. RETURN HASIL VALIDASI
    # =====================================

    return {
        "total_rows": len(valid_rows) + len(invalid_rows),
        "valid_count": len(valid_rows),
        "invalid_count": len(invalid_rows),
        "validated_saved_count": len(validated_objects),
        "quarantine_saved_count": len(quarantine_objects),
        "valid_rows": valid_rows,
        "invalid_rows": invalid_rows
    }