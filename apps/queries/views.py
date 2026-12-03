import json
from uuid import UUID

from django.http import JsonResponse
from django.views.decorators.http import require_POST

from apps.datasets.models import Dataset, DatasetVersion, DatasetColumn
from apps.queries.services import execute_query, serialize_query_result


@require_POST
def query_preview(request):

    # =====================================================
    # 1. AUTHENTICATION
    # =====================================================

    if not request.user.is_authenticated:
        return JsonResponse({
            "error": {
                "code": "UNAUTHORIZED",
                "message": "Silakan login terlebih dahulu."
            }
        }, status=401)

    # =====================================================
    # 2. PARSE JSON
    # =====================================================

    try:
        payload = json.loads(request.body)

    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({
            "error": {
                "code": "INVALID_JSON",
                "message": "Format JSON tidak valid."
            }
        }, status=400)

    if not isinstance(payload, dict):
        return JsonResponse({
            "error": {
                "code": "INVALID_QUERY_FORMAT",
                "message": "Request harus berupa JSON object."
            }
        }, status=400)

    # =====================================================
    # 3. VALIDATE DATASET ID
    # =====================================================

    dataset_id = payload.get("dataset_id")

    if not dataset_id:
        return JsonResponse({
            "error": {
                "code": "MISSING_DATASET_ID",
                "message": "dataset_id wajib diisi."
            }
        }, status=400)

    try:
        dataset_id = UUID(str(dataset_id))

    except (ValueError, TypeError, AttributeError):
        return JsonResponse({
            "error": {
                "code": "INVALID_DATASET_ID",
                "message": "Format dataset_id tidak valid."
            }
        }, status=400)

    # =====================================================
    # 4. DATASET OWNERSHIP
    # =====================================================

    dataset = Dataset.objects.filter(
        id=dataset_id,
        owner=request.user
    ).first()

    if not dataset:
        return JsonResponse({
            "error": {
                "code": "DATASET_NOT_FOUND",
                "message": "Dataset tidak ditemukan."
            }
        }, status=404)

    # =====================================================
    # 5. GET DATASET VERSION
    # =====================================================

    version = DatasetVersion.objects.filter(
        dataset=dataset
    ).order_by("-created_at").first()

    if not version:
        return JsonResponse({
            "error": {
                "code": "VERSION_NOT_FOUND",
                "message": "Versi dataset belum tersedia."
            }
        }, status=404)

    # =====================================================
    # 6. VALIDATED DATA CHECK
    # =====================================================

    if not version.validated_rows.exists():
        return JsonResponse({
            "error": {
                "code": "NO_VALIDATED_DATA",
                "message": "Dataset belum memiliki data tervalidasi."
            }
        }, status=422)

    # =====================================================
    # 7. QUERY PARAMETERS
    # =====================================================

    group_by = payload.get("group_by")
    measures = payload.get("measures", [])
    filters = payload.get("filters", [])
    limit = payload.get("limit", 100)

    if not isinstance(measures, list):
        return JsonResponse({
            "error": {
                "code": "INVALID_MEASURES",
                "message": "measures harus berupa array."
            }
        }, status=400)

    if not isinstance(filters, list):
        return JsonResponse({
            "error": {
                "code": "INVALID_FILTERS",
                "message": "filters harus berupa array."
            }
        }, status=400)

    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 500:
        return JsonResponse({
            "error": {
                "code": "INVALID_LIMIT",
                "message": "limit harus berupa angka antara 1 sampai 500."
            }
        }, status=400)

    if len(measures) > 1 or len(filters) > 1:
        return JsonResponse({
            "error": {
                "code": "UNSUPPORTED_QUERY",
                "message": (
                    "Saat ini preview mendukung maksimal "
                    "satu measure dan satu filter."
                )
            }
        }, status=400)

    # =====================================================
    # 8. VALIDATE QUERY COLUMNS
    # =====================================================

    available_columns = {
        column.key: column
        for column in DatasetColumn.objects.filter(
            version=version
        )
    }

    if group_by and group_by not in available_columns:
        return JsonResponse({
            "error": {
                "code": "INVALID_GROUP_COLUMN",
                "message": "Kolom Group By tidak ditemukan."
            }
        }, status=400)

    try:

        sum_column = None

        if measures:

            measure = measures[0]

            if not isinstance(measure, dict):
                raise ValueError("Format measure tidak valid.")

            # Mendukung nama aggregation dan operation.
            aggregation = (
                measure.get("aggregation")
                or measure.get("operation")
            )

            aggregation = str(aggregation or "").strip().lower()

            if aggregation != "sum":
                raise ValueError(
                    "Saat ini hanya operasi SUM yang didukung."
                )

            sum_column = measure.get("column")

            if not sum_column:
                raise ValueError("Kolom measure wajib diisi.")

            if sum_column not in available_columns:
                raise ValueError(
                    "Kolom Measure tidak ditemukan dalam dataset."
                )

            measure_type = available_columns[sum_column].type

            if measure_type not in ["integer", "decimal"]:
                raise ValueError(
                    "Measure Column harus menggunakan tipe numerik."
                )

        # =================================================
        # 9. FILTER VALIDATION
        # =================================================

        filter_column = None
        filter_operator = None
        filter_value = None

        if filters:

            filter_item = filters[0]

            if not isinstance(filter_item, dict):
                raise ValueError("Format filter tidak valid.")

            filter_column = filter_item.get("column")
            filter_operator = filter_item.get("operator")
            filter_value = filter_item.get("value")

            if not filter_column or filter_value is None:
                raise ValueError(
                    "Kolom dan nilai filter wajib diisi."
                )

            if filter_column not in available_columns:
                raise ValueError(
                    "Kolom filter tidak ditemukan dalam dataset."
                )

        # =================================================
        # 10. EXECUTE QUERY ENGINE
        # =================================================

        result = execute_query(
            version_id=version.id,
            group_column=group_by,
            sum_column=sum_column,
            filter_column=filter_column,
            filter_operator=filter_operator,
            filter_value=filter_value
        )

        # =================================================
        # 11. LIMIT RESULTS
        # =================================================

        truncated = len(result) > limit
        result = result[:limit]

        # =================================================
        # 12. RESPONSE COLUMNS
        # =================================================

        if result:

            columns = list(result[0].keys())

        elif group_by and sum_column:

            columns = [
                group_by,
                f"total_{sum_column}"
            ]

        else:

            columns = list(available_columns.keys())

        # =================================================
        # 13. JSON RESPONSE
        # =================================================

        return JsonResponse({
            "version_id": str(version.id),
            "columns": columns,
            "rows": serialize_query_result(result),
            "truncated": truncated,
            "last_extracted_at": (
                version.last_extracted_at.isoformat()
                if version.last_extracted_at
                else None
            )
        })

    except ValueError as error:

        return JsonResponse({
            "error": {
                "code": "INVALID_QUERY",
                "message": str(error)
            }
        }, status=400)
