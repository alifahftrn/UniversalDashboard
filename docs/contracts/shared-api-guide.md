# Universal Dashboard Studio — Shared API Integration Guide

Version: 1.0
Date: 2026-11-30
Owner: PIC 1 — Core Backend, Security & Integration
Audience: PIC 2, PIC 3, PIC 4

## 1. Purpose

Panduan ini menjelaskan penggunaan Shared API Utilities
untuk menjaga konsistensi implementasi API antar-modul.

Referensi utama:

- api-standard.md
- data-pipeline-standard.md
- openapi-v1.yaml
- authorization.md

Jika terdapat perbedaan, gunakan kontrak API resmi dan
koordinasikan perubahan dengan PIC 1.

## 2. Shared API Structure

```text
apps/core/api/
├── __init__.py
├── responses.py
├── exceptions.py
├── middleware.py
├── decorators.py
├── validators.py
├── permissions.py
└── contracts.py
```

Seluruh PIC wajib menggunakan utility bersama dan tidak
membuat implementasi response, authentication, authorization,
atau request validation yang terpisah tanpa koordinasi.

## 3. API Standards

- Prefix: /api/v1/
- Format: JSON UTF-8.
- Public identifier: UUID.
- Timestamp: ISO 8601 UTC dengan akhiran Z.
- Decimal: string.
- Missing value: null.
- NaN dan Infinity tidak diperbolehkan.
- Success response tanpa wrapper success/data.
- Error response menggunakan standard error envelope.
- Request ID dibuat oleh server.
- Authentication menggunakan Django session.
- Unsafe HTTP methods membutuhkan CSRF protection.

## 4. Authentication and Role Authorization

Gunakan decorator api_role_required untuk melindungi
setiap endpoint sesuai role yang diperbolehkan.

```python
from apps.core.api.decorators import api_role_required
from django.views.decorators.http import require_GET


@api_role_required("Admin", "Editor")
@require_GET
def example_view(request):
    ...
```

Anonymous request yang mencapai pemeriksaan authentication
mendapat HTTP 401.

User dengan role yang tidak sesuai mendapat HTTP 403.

User nonaktif dan user tanpa role tidak diperbolehkan
mengakses endpoint yang dilindungi.

CSRF middleware dapat menolak unsafe request sebelum
authentication decorator dijalankan.

Jangan menggunakan role_required untuk endpoint API.
Decorator tersebut diperuntukkan bagi halaman HTML.

## 5. API Access Matrix

| Operation | Admin | Editor | Viewer |
| --- | --- | --- | --- |
| List datasets | Yes | Yes | No |
| Create extraction | Yes | No | No |
| Read job status | Yes | No | No |
| Query preview | Yes | Yes | No |
| Create dashboard | Yes | Yes | No |
| Read dashboard | Yes | Yes | Yes |
| Update dashboard | Yes | Yes | No |

Role authorization bukan pengganti object authorization.

Semua akses tetap membutuhkan pemeriksaan izin
terhadap resource terkait.

## 6. Success Response

Gunakan api_success untuk mengembalikan JSON response.

```python
from apps.core.api.responses import api_success


response = api_success(
    request,
    {
        "job_id": job_id,
        "status": "queued",
    },
    status=202,
)
```

HTTP success status yang didukung:

- 200 OK
- 201 Created
- 202 Accepted

Jangan membuat wrapper success/data tambahan.

Struktur payload harus mengikuti schema endpoint
pada openapi-v1.yaml.

## 7. Error Response

Gunakan APIError untuk menyampaikan error yang aman.

```python
from apps.core.api.exceptions import APIError


raise APIError(
    code="INVALID_COLUMN",
    message="Kolom tidak valid",
    status=400,
)
```

Untuk mengembalikan error response secara langsung:

```python
from apps.core.api.responses import api_error


response = api_error(
    request,
    code="INVALID_REQUEST",
    message="Invalid request.",
    status=400,
)
```

Standard error response:

```json
{
  "error": {
    "code": "INVALID_COLUMN",
    "message": "Kolom tidak valid",
    "request_id": "00000000-0000-4000-8000-000000000003"
  }
}
```

Jangan memasukkan credential, SQL internal, traceback,
physical table name, atau informasi sensitif ke dalam
error message.

## 8. HTTP Status and Error Codes

| HTTP | Error Code |
| --- | --- |
| 400 | INVALID_REQUEST |
| 400 | INVALID_COLUMN |
| 400 | INVALID_FILTER |
| 400 | INVALID_AGGREGATION |
| 401 | AUTHENTICATION_REQUIRED |
| 403 | PERMISSION_DENIED |
| 403 | CSRF_FAILED |
| 404 | NOT_FOUND |
| 405 | METHOD_NOT_ALLOWED |
| 409 | JOB_CONFLICT |
| 409 | VERSION_CONFLICT |
| 422 | VALIDATION_FAILED |
| 429 | RATE_LIMITED |
| 500 | INTERNAL_ERROR |
| 503 | SERVICE_UNAVAILABLE |

HTTP 405 harus mempertahankan header Allow.

HTTP 429 menggunakan Retry-After apabila diketahui.

Kode error tambahan memerlukan koordinasi dengan PIC 1.

## 9. JSON Request Validation

Gunakan parse_json_body untuk membaca JSON request.

```python
from apps.core.api.validators import parse_json_body


payload = parse_json_body(request)
```

Validator memeriksa:

- Content-Type application/json.
- UTF-8 encoding.
- JSON syntax.
- JSON object sebagai root.
- Duplicate JSON keys.
- Non-finite numbers.
- Maximum request body 1 MiB.

Batas tersebut diperuntukkan bagi request JSON biasa,
bukan file upload atau internal extraction batch.

Setiap PIC tetap bertanggung jawab melakukan validasi
field, UUID, tipe data, dan aturan domain.

Field yang tidak dikenal harus ditolak sesuai kontrak.

Jangan menerima owner_id atau user_id dari client
sebagai dasar pemberian permission.

## 10. Object-Level Permissions

Gunakan scope_objects untuk memfilter daftar resource.

```python
from apps.core.api.permissions import scope_objects


datasets = scope_objects(
    Dataset.objects.all(),
    request.user,
    owner_lookup="owner_id",
    granted_ids=authorized_dataset_ids,
)
```

Gunakan get_scoped_object untuk mengambil resource tertentu.

```python
from apps.core.api.permissions import get_scoped_object


dataset = get_scoped_object(
    Dataset.objects.all(),
    request.user,
    dataset_id,
    owner_lookup="owner_id",
    granted_ids=authorized_dataset_ids,
)
```

Nama model dan field pada contoh bersifat ilustratif.

Ketentuan:

- Default deny.
- Scope ditentukan oleh backend.
- granted_ids berasal dari izin yang sah.
- Grant harus sesuai dengan tindakan yang dilakukan.
- Read permission tidak memberikan write permission.
- Admin tidak mendapatkan bypass otomatis.
- Superuser access membutuhkan kebijakan eksplisit dan audit.
- Resource yang tidak ditemukan atau tidak berizin
  dikembalikan sebagai HTTP 404.
- Pagination dan count dilakukan setelah permission filtering.

Untuk MVP tanpa sharing model, gunakan ownership
sesuai kebijakan resource.

Utility ini bukan implementasi lengkap sharing model.
Setiap domain bertanggung jawab terhadap aturan izin
dan kepemilikan resource masing-masing.

## 11. CSRF Protection

Gunakan Django session authentication.

Frontend same-origin harus mengirim CSRF token yang sah
untuk POST, PATCH, dan unsafe HTTP methods lainnya.

```javascript
fetch("/api/v1/queries/preview/", {
    method: "POST",
    credentials: "same-origin",
    headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": csrfToken
    },
    body: JSON.stringify(payload)
});
```

csrfToken berasal dari mekanisme CSRF Django.

Jangan menggunakan csrf_exempt untuk endpoint session API.

Query preview tetap membutuhkan CSRF walaupun tidak
mengubah data sumber.

## 12. Request ID and Cache Control

APIMiddleware membuat UUID request ID dari server.

Header X-Request-ID digunakan untuk menghubungkan
request, response, dan diagnostic logging.

Request ID dari client tidak dipercaya.

Respons error menggunakan request ID yang sama
dengan header X-Request-ID.

API response menggunakan Cache-Control: no-store.

Kebijakan HTTP cache tersebut tidak melarang penggunaan
internal query cache yang memiliki scope aman.

Request ID berbeda dari extraction job ID.

## 13. PIC 2 Integration

Scope:

- External database connections.
- Connection testing.
- Extraction.
- Scheduling.
- Job monitoring.
- Credential encryption.

Planned API endpoints:

POST /api/v1/extractions/
GET /api/v1/jobs/{id}/

Requirements:

- Extraction dan job status hanya untuk Admin berizin.
- Periksa source, dataset, dan job ownership.
- External database access bersifat read-only.
- Credential dienkripsi menggunakan Fernet.
- Encryption key terpisah dari Django SECRET_KEY.
- Credential dan encryption key tidak masuk GitHub.
- Password plaintext dan ciphertext tidak dikirim
  melalui API response.
- Job dibuat secara durabel sebelum HTTP 202.
- Job conflict ditangani secara atomik.
- Retry tidak menghasilkan duplicate ingestion.
- Periksa kembali izin sebelum menjalankan job.

Fernet implementation: PIC 2.
Credential security review: PIC 1.

## 14. PIC 3 Integration

Scope:

- Dataset management.
- Raw, staging, validated, quarantine.
- Transformation.
- Data validation.
- Internal query processing.
- Query caching.

Planned API endpoints:

GET /api/v1/datasets/
POST /api/v1/queries/preview/

Requirements:

- Dataset list hanya berisi versi aktif tervalidasi
  dan resource yang diizinkan.
- Query hanya mengakses internal validated storage.
- Query preview hanya untuk Admin dan Editor berizin.
- Resolve version_id sesuai kontrak.
- Validasi column, filter, aggregation, dan limit.
- Query result rows menggunakan array of arrays.
- Decimal dan timestamp dinormalisasi sebelum response.
- Cache tidak boleh menyebabkan kebocoran data antar-user.
- Permission diperiksa sebelum cache hit.
- Failed publish tidak mengganti active version.

Dashboard tidak menjalankan external extraction
ketika melakukan refresh.

## 15. PIC 4 Integration

Scope:

- Visualization.
- Dashboard builder.
- Dashboard rendering.
- Templates.
- Export.

Planned API endpoints:

POST /api/v1/dashboards/
GET /api/v1/dashboards/{id}/
PATCH /api/v1/dashboards/{id}/

Requirements:

- Create dan update hanya untuk Admin/Editor berizin.
- Viewer hanya dapat membaca dashboard yang diizinkan.
- Periksa permission seluruh dataset yang terhubung.
- Validasi widget configuration, binding, dan layout.
- Ownership tidak dapat diubah melalui payload.
- Viewer tidak diberikan generic query preview access.
- Dashboard rendering menggunakan internal dataset.
- Periksa permission kembali sebelum export.

Endpoint tambahan membutuhkan persetujuan kontrak.

## 16. API Routing and Service Boundaries

PIC 1 mengelola prefix dan routing induk.

Setiap PIC mengelola URL configuration dan API view
pada domain masing-masing.

API view bertanggung jawab untuk:

- Authentication.
- Authorization.
- Request validation.
- Object permission.
- Service invocation.
- Response formatting.

Domain service tidak bergantung pada HttpRequest,
HTML template, atau HTTP response.

Jangan mendaftarkan temporary test URLs ke routing utama.

Endpoint bisnis hanya boleh diaktifkan setelah
domain implementation dan security testing lulus.

## 17. OpenAPI Contract Testing

Shared contract validator tersedia pada:

apps/core/api/contracts.py

Contoh penggunaan:

```python
from apps.core.api.contracts import (
    load_openapi,
    validate_request_payload,
    validate_response_payload,
)


document = load_openapi()

validate_request_payload(
    document,
    "/queries/preview/",
    "post",
    payload,
)

validate_response_payload(
    document,
    "/queries/preview/",
    "post",
    200,
    response_payload,
)
```

Contract utilities diperuntukkan bagi pengujian.

Jangan membaca dan memvalidasi dokumen OpenAPI
berulang kali pada setiap production request.

OpenAPI validation bukan pengganti business validation
atau object authorization.

## 18. Testing

Jalankan:

```powershell
python -m pip install -r requirements.txt
python -m pip check
python manage.py check --database default
python manage.py test --keepdb
```

Shared API test modules:

- apps.core.test_api
- apps.core.test_api_auth
- apps.core.test_api_permissions
- apps.core.test_api_contract
- apps.core.test_api_security

Foundation baseline per 30 November 2026:

141 tests passed.

Setiap PIC wajib menambahkan domain tests sendiri.

Minimum domain security testing:

- Anonymous access.
- Invalid role.
- Unauthorized resource access.
- Missing or invalid CSRF.
- Invalid request payload.
- Method not allowed.
- Sensitive information disclosure.
- Successful authorized access.
- Read and write permission isolation.
- Domain-specific security invariants.

## 19. Git Workflow

- Development dilakukan pada feature branch masing-masing.
- Commit dibuat per subfeature.
- Push dilakukan untuk menyimpan perubahan dan menjalankan CI.
- Pull Request dibuat per milestone atau kebutuhan integrasi.
- Base integration branch adalah develop.
- CI dan review harus berhasil sebelum merge.
- Main digunakan untuk release yang siap digunakan.

Perubahan kontrak harus dikoordinasikan dengan
producer, consumer, dan PIC 1.

## 20. Implementation Status

Available foundation:

- Shared API response utilities.
- Standard API exceptions.
- Request ID middleware.
- CSRF error handling.
- API authentication and role authorization.
- JSON request validation.
- Object permission utilities.
- OpenAPI contract testing.
- Foundation security integration testing.

Pending domain integration:

- Actual business endpoint activation.
- Parent API routing integration.
- Resource ownership and sharing models.
- Audited administrative access.
- Credential encryption security review.
- Dataset and dashboard permission integration.
- Cache authorization.
- Extraction and publish integration.
- Production security review.

Foundation tests menggunakan resource simulasi.
Kelulusan foundation tests tidak berarti seluruh
business endpoint telah aman atau siap production.