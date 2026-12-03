from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from apps.datasets.models import Dataset, DatasetVersion


def dataset_list(request):

    print("DEBUG 1: dataset_list dipanggil")

    if not request.user.is_authenticated:
        print("DEBUG 2: User belum login")

        return JsonResponse({
            "error": "Unauthorized"
        }, status=401)

    print("DEBUG 3: User login:", request.user.username)

    datasets = Dataset.objects.filter(
        owner=request.user
    ).order_by("-created_at")

    print("DEBUG 4: Query dataset berhasil")

    data = [
        {
            "id": str(dataset.id),
            "name": dataset.name,
            "description": dataset.description,
        }
        for dataset in datasets
    ]

    print("DEBUG 5: Data berhasil disusun")

    return JsonResponse({
        "datasets": data
    })


def dataset_columns(request, dataset_id):

    # Periksa autentikasi
    if not request.user.is_authenticated:
        return JsonResponse({
            "error": {
                "code": "UNAUTHORIZED",
                "message": "Silakan login terlebih dahulu."
            }
        }, status=401)

    # Ambil dataset milik pengguna
    dataset = get_object_or_404(
        Dataset,
        id=dataset_id,
        owner=request.user
    )

    # Ambil versi dataset terbaru
    version = DatasetVersion.objects.filter(
        dataset=dataset
    ).order_by("-created_at").first()

    if not version:
        return JsonResponse({
            "error": {
                "code": "VERSION_NOT_FOUND",
                "message": "Dataset belum memiliki versi."
            }
        }, status=404)

    # Ambil metadata kolom
    columns = version.columns.all().values(
        "key",
        "type",
        "nullable"
    )

    return JsonResponse({
        "dataset_id": str(dataset.id),
        "dataset_name": dataset.name,
        "version_id": str(version.id),
        "columns": list(columns)
    })

