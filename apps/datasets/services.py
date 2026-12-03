from django.db import transaction

from apps.datasets.models import (
    Dataset,
    DatasetVersion,
    DatasetColumn,
    RawDatasetRow,
)


@transaction.atomic
def create_dataset(name, description=""):
    """
    Membuat dataset baru.
    """
    dataset = Dataset.objects.create(
        name=name,
        description=description,
    )

    return dataset


@transaction.atomic
def create_dataset_version(dataset_id, last_extracted_at=None):
    """
    Membuat versi baru untuk dataset.
    """
    dataset = Dataset.objects.get(id=dataset_id)

    version = DatasetVersion.objects.create(
        dataset=dataset,
        status="raw",
        row_count=0,
        last_extracted_at=last_extracted_at,
    )

    return version


@transaction.atomic
def save_dataset_columns(version_id, columns):
    """
    Menyimpan metadata kolom untuk suatu versi dataset.

    Format:
    [
        {
            "key": "vendor",
            "type": "string",
            "nullable": False
        },
        {
            "key": "amount",
            "type": "decimal",
            "nullable": False
        }
    ]
    """
    version = DatasetVersion.objects.get(id=version_id)

    saved_columns = []

    for column in columns:
        saved_column = DatasetColumn.objects.create(
            version=version,
            key=column["key"],
            type=column["type"],
            nullable=column.get("nullable", True),
        )

        saved_columns.append(saved_column)

    return saved_columns


@transaction.atomic
def update_dataset_version(version_id, row_count, status):
    """
    Memperbarui jumlah baris dan status versi dataset.
    """
    version = DatasetVersion.objects.select_for_update().get(
        id=version_id
    )

    version.row_count = row_count
    version.status = status

    version.save(
        update_fields=["row_count", "status"]
    )

    return version


@transaction.atomic
def save_raw_dataset_rows(version_id, rows):
    """
    Menyimpan data mentah ke raw.dataset_rows
    menggunakan bulk_create.

    Format:
    [
        {
            "vendor": "ABC",
            "amount": "150000"
        },
        {
            "vendor": "XYZ",
            "amount": "250000"
        }
    ]
    """

    # Validasi format data
    if not isinstance(rows, list):
        raise ValueError("Rows harus berbentuk list.")

    if not all(isinstance(row, dict) for row in rows):
        raise ValueError(
            "Setiap baris harus berbentuk dictionary."
        )

    # Mengunci versi selama proses penyimpanan
    version = DatasetVersion.objects.select_for_update().get(
        id=version_id
    )

    # Menyiapkan data raw
    raw_rows = [
        RawDatasetRow(
            version=version,
            row_number=index,
            data=row,
        )
        for index, row in enumerate(rows, start=1)
    ]

    # Menyimpan data secara batch
    RawDatasetRow.objects.bulk_create(
        raw_rows,
        batch_size=1000
    )

    # Memperbarui jumlah baris
    version.row_count = len(rows)

    version.save(
        update_fields=["row_count"]
    )

    return len(raw_rows)
