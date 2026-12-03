# Universal Dashboard Studio — Data Pipeline Standard v1

Owner: PIC 1; implementasi PIC 2 dan PIC 3, consumer PIC 4.  
Baseline implementasi MVP; review kompatibilitas lintas PIC sebelum merge. Referensi RFC v2.3 §02, §06, §09, §16 dan panduan integrasi PIC 2/3.

## 1. Jalur data dan batas tanggung jawab

`External source → PIC 2 connector/worker → PIC 3 storage(raw) → staging → validation → validated/quarantine → internal query/cache → PIC 4 dashboard`.

| PostgreSQL schema | Pemilik operasi | Aturan |
| --- | --- | --- |
| app | tiap PIC sesuai domain | metadata Django ORM, search_path=app; migrations metadata |
| raw | PIC 3 storage; PIC 2 pengirim batch | snapshot sumber disegel immutable; tidak diedit engine |
| staging | PIC 3 | versi kerja, transformasi |
| validated | PIC 3 | versi lulus aturan, immutable setelah publish |
| quarantine | PIC 3 | row gagal, reason/rule, lineage; akses terbatas |

PIC 2 hanya source metadata/test/preview terbatas/extraction; koneksi sumber read-only dengan akun yang tidak memiliki izin tulis, allowlist target dan timeout. PIC 3 tidak membuka koneksi eksternal. PIC 4 hanya query/cache internal. Refresh, filter, cache expired, export tidak boleh memicu connector/extraction.

Nama fisik tabel dibuat server dan schema-qualified; jangan terima identifier fisik mentah dari client, jangan kirim ke browser. Django migration mengelola metadata; dynamic physical storage dikelola service. Jangan menambah tabel fact/dim wajib karena dataset dinamis. Peran read-only terpisah untuk query internal, tanpa akses raw/staging/quarantine kecuali service yang memang berwenang; enforce dataset scope selain grant DB. Jangan menggunakan kredensial app owner untuk custom SQL.

## 2. Service interface lintas PIC

Nama dasar mengikuti RFC; keyword batch key dan seal merupakan keputusan implementasi tambahan untuk memenuhi idempotensi/raw immutable. Signature ini adalah kontrak Python yang disepakati sebagai target, bukan fungsi yang sudah tersedia.

```python
connector.read_batches(source_id, selection)
storage.begin_version(dataset_id, job_id, columns)
storage.write_batch(version_id, rows, *, batch_key)
storage.seal_raw(version_id)
pipeline.run(version_id, recipe_id)
storage.publish(version_id)
```

- Connector PIC 2 mengembalikan `columns` dan iterator batch berurutan; `selection` berasal dari konfigurasi sumber berizin yang tersimpan, bukan SQL dari client. Batch berisi row array/list sesuai urutan columns. Nilai mengikuti tipe kanonis; pada boundary JSON decimal string, date/datetime ISO, null. Ingest nilai invalid yang masih dapat direpresentasikan sebagai data mentah untuk validasi; jangan silently cast atau buang baris. Kesalahan struktur batch gagal run.
- Begin version PIC 3 membuat metadata versi kerja berstatus `staging` dan raw ingest area privat. Source/job/recipe ditelusuri dari metadata yang dibekukan untuk run. Versi raw ditandai `raw` setelah `seal_raw`; raw immutable setelah seal (termasuk tidak menambah batch). Area ingest belum disegel tidak boleh menjadi sumber analitik.
- Batch key deterministik `job_id:batch_index` (index mulai 0); unique per versi, payload checksum internal. Batch ledger + write rows dalam transaksi yang sama. Key dan checksum sama adalah no-op sukses; key sama payload berbeda adalah konflik dan run gagal. Retry hanya bila batch identik dapat direproduksi; jika stream berubah, fail run dan jalankan job baru. Jangan mengklaim exactly-once sumber tanpa snapshot konsisten.
- `pipeline.run` membaca raw yang sudah disegel dan membuat kandidat versi staging baru dengan lineage ke raw. Transform, validation, quarantine; hasil berupa ID kandidat versi. Tidak mengubah raw atau active version. Kandidat lulus aturan yang dikonfigurasi dapat diterbitkan. Invalid rows masuk quarantine; critical rule failure atau tidak memenuhi acceptance policy gagal run, bukan publish parsial tanpa indikator.
- `storage.publish` memverifikasi kandidat, izin dan job lock; materialisasi validated dan pindah active pointer dalam transaksi atomik yang konsisten dengan status JobRun sukses. Cache invalidation setelah commit (version_id dan izin tetap diperiksa sehingga cache lama tidak terbaca sebagai active). Versi sukses lama tetap tersedia sesuai kebijakan retention. Jika gagal, pointer tetap lama; kandidat failed dan partial storage di-cleanup terkontrol.

## 3. Metadata, status dan lineage

| Entitas | Minimum |
| --- | --- |
| Dataset | dataset_id UUID, owner/scope, source_id, active_version_id nullable, selection/recipe ref |
| DatasetVersion | version_id UUID, dataset_id, parent/raw version reference, job_id, columns, status, row_count, last_extracted_at |
| JobRun | job_id UUID, dataset_id, source_id, status, row_count, error_code, created/started/finished timestamps, version_id nullable |
| Quarantine entry | job_id, version reference, row reference, rule/error, restricted raw value where necessary |

Job: queued → running → success/failed; queued boleh failed jika dispatch gagal. Version: staging (ingest) → raw; kandidat staging terpisah → validated/failed. Hanya validated yang bisa menjadi active. Row count raw = seluruh row yang diterima, validated = row hasil transform yang diterbitkan, quarantine = row/issue gagal (jumlah issue bisa lebih besar dari row). Simpan metrik pada tiap tahap; join/agregasi bisa mengubah jumlah baris. Timestamps UTC, `last_extracted_at` merepresentasikan waktu selesai source extraction, bukan render time.

## 4. Scheduling, lock, failure

MVP: Django management command + OS scheduler. Job request/scheduler membuat JobRun durabel; worker mengambil queued secara atomik. Satu job queued/running per dataset (transactional lock/constraint); scheduler tidak membuat duplikat saat job aktif. Scheduler menggunakan service identity/konfigurasi scope yang disetujui dan audit; recheck izin/source sebelum eksekusi. Worker tidak menerima credential dari API payload. Retry hanya untuk transient failure, default maksimum 3 total percobaan dengan bounded backoff; fail stale job melalui mekanisme lease/recovery yang aman, jangan publish dari worker kehilangan lease. Sumber offline tidak memengaruhi versi aktif. Full extraction MVP; incremental belum aktif sampai watermark/update/delete/retry semantics disepakati.

## 5. Batas resource awal (development/test)

| Kontrol | Nilai awal |
| --- | --- |
| Source explorer preview | max 500 rows (RFC) |
| Query preview | default 100; max 10.000 rows (RFC max) |
| Pandas JOIN | max 50.000 rows/input (RFC); max 100.000 output rows |
| Extraction batch | default max 1.000 rows dan 4 MiB payload per batch; split batch, fail jika satu row melampaui batas |
| Join memory guard | max 128 MiB total input/output estimasi, ukur deep memory; prefer SQL internal untuk data besar |
| Internal query statement timeout | 30 detik |
| External connect / read statement timeout | 10 / 60 detik, adapter-specific |
| Cache TTL | 300 detik; key = version_id + normalized query + access scope |
| JSON request body | 1 MiB untuk endpoint JSON v1; file upload memiliki policy tersendiri |

Batas ini default pengujian tambahan (bukan SLA produksi); konfigurasi server boleh diperketat. Limit preview tidak membatasi raw extraction diam-diam. Extraction volume/window, file upload, quota, retention, concurrency global, total runtime dan resource hard cap perlu kebijakan admin sebelum produksi; bila tidak terkonfigurasi jangan membuka job produksi. Timeout per statement bukan batas total job; worker harus punya deadline/lease. Jangan mengandalkan estimasi memory sebagai satu-satunya proteksi; hindari materialisasi join tak terbatas, guard output sebelum alokasi dan gunakan proses berlimit. Jangan silent truncation pada dataset/KPI.

## 6. Security dan test acceptance

SQL parameterized untuk nilai, allowlist kolom/tabel/op, parser/guard untuk custom SQL dan role read-only; SELECT/WITH saja tidak cukup. Formula parser AST whitelist, tanpa eval/exec. Credential terenkripsi via PIC 1, tidak disimpan di log/fixture. Cache cek akses sebelum hit; scope berubah invalidate. Audit job, publish, akses sensitif; raw/quarantine tunduk izin dan retention.

Wajib test: source read-only; schema mapping; raw immutable; batch retry identik/conflict; seal/pipeline/publish; dua concurrent jobs; worker crash/retry; failed validation/extraction mempertahankan active pointer; lineage/count; denied access/cache; query/filter/refresh/export saat source offline. Demo fixture: valid 3 rows, A=500000.00 dan B=1200000.00 sesuai RFC; cocokkan fixture repository aktual sebelum assertion final.

## 7. Handoff dan perubahan

PIC 2 → PIC 3: source_id, dataset_id, job_id, columns, iterator batch, batch_key. PIC 3 → PIC 2: candidate/validated version_id dan hasil run; PIC 3 → PIC 4: dataset metadata dan query result sesuai OpenAPI. PIC 1: API utility/auth/ownership/CI; review storage boundary dan keamanan. Ubah interface/kontrak hanya setelah producer, consumer, PIC 1 review; update test dan fixtures. Semua endpoint/data service ini target implementasi, bukan klaim sudah berjalan.


## 8. Analytical Storage Extension (Draft Revision)

Status: proposed extension to Data Pipeline Standard v1.
Owner: PIC 1.
Required reviewers: PIC 2, PIC 3, and PIC 4.

### 8.1. Architecture

External Source
-> Extraction
-> Raw Snapshot
-> Transformation
-> Validation
-> Validated Dataset
-> Optional Data Mart
-> Internal Query Engine
-> Cache
-> Dashboard

The validated dataset remains the authoritative source
for analytical queries.

Data Mart is an optional optimization layer and must
not replace the validated dataset.

### 8.2. PostgreSQL Schema Ownership

| Schema | Owner | Responsibility |
| --- | --- | --- |
| app | Domain owner | Application metadata |
| raw | PIC 3 | Immutable source snapshots |
| staging | PIC 3 | Working dataset versions |
| validated | PIC 3 | Published validated datasets |
| quarantine | PIC 3 | Invalid rows and validation issues |
| mart | PIC 1 | Analytical storage and pre-aggregation |

The default search_path remains app.

All physical analytical table names must be generated
by the server and explicitly schema-qualified.

The mart schema must be initialized through
scripts/init_schemas.sql and Django migrations.

### 8.3. Data Mart Design

Data Marts must support dynamic datasets.

Do not require a fixed sales-specific fact or
dimension schema.

A Data Mart definition must support:

- Dataset reference.
- Source dataset version.
- Selected dimensions.
- Selected measures.
- Aggregation operations.
- Optional date grouping.
- Build status.
- Build timestamps.
- Row count.
- Internal physical storage reference.
- Definition revision.
- Ownership and access scope.

Not every dataset requires a Data Mart.

### 8.4. Supported Analytical Operations

Initial analytical operations:

- SUM
- COUNT
- MIN
- MAX
- AVG
- Filtering
- Grouping
- Sorting
- Date grouping

All analytical operations must be validated against
the published dataset column definitions.

AVG must preserve the required sum and count
components when aggregated results are combined.

Unsupported operations must use the validated
dataset query path or return a contract-compliant error.

### 8.5. Data Mart Lifecycle

Data Mart build statuses:

- pending
- building
- ready
- failed
- stale

A build must reference a specific immutable
validated dataset version.

Data Mart construction must not modify raw,
staging, validated, or quarantine storage.

New analytical storage must be built separately
from the currently available analytical storage.

A failed build must not damage the previous
successful analytical build.

Only complete and verified builds may become ready.

Concurrent builds for the same definition and
dataset version must be controlled.

### 8.6. ETL Integration

Successful dataset publication is the prerequisite
for Data Mart construction.

The proposed integration sequence is:

1. PIC 2 completes source extraction.
2. PIC 3 seals the raw dataset version.
3. PIC 3 performs transformation and validation.
4. PIC 3 publishes the validated dataset atomically.
5. A durable analytical build request becomes available.
6. PIC 1 builds the analytical representation.
7. PIC 1 verifies and publishes the analytical build.
8. PIC 3 query engine may select the compatible build.
9. PIC 4 consumes the existing query response contract.

Data Mart construction is not part of the external
source extraction transaction.

A Data Mart build failure must not invalidate
an already published validated dataset.

Dashboard refresh must never trigger external
source extraction.

### 8.7. Version Consistency

A Data Mart may only serve queries for its exact
source dataset version.

For queries targeting the active dataset, the
analytical source version must match the active
validated dataset version.

A newer dataset publication must make previous
builds ineligible for active-version queries.

A stale Data Mart must not be served as current data.

Historical builds may only be accessed through
authorized historical-version queries when supported.

### 8.8. Query Engine Integration

The query engine must evaluate whether a Data Mart
can answer the requested query correctly.

Eligibility must consider:

- Dataset version.
- Dimensions.
- Measures.
- Aggregation semantics.
- Filters.
- Date grouping.
- Access scope.
- Build status.

If no compatible Data Mart exists, execute the
query against the authorized validated dataset.

Data Mart usage must not change query semantics
or bypass resource authorization.

PIC 3 retains ownership of the public query API.

PIC 1 owns the analytical optimization services.

### 8.9. Cache Consistency

Analytical cache keys must account for:

- Dataset ID.
- Dataset version ID.
- Normalized query definition.
- Access scope.
- Data Mart build identity, when applicable.

Authorization must be checked before cache access.

Changes to access scope must invalidate or make
previous cache entries inaccessible.

Cache expiration must not trigger source extraction.

### 8.10. Security

The analytical query database role must be read-only.

Application metadata ownership does not grant
unrestricted analytical data access.

User-provided physical SQL identifiers are forbidden.

SQL values must be parameterized.

Column names and aggregation operations must be
validated using server-side allowlists.

Physical table names and internal database errors
must not be exposed to API consumers.

Aggregated data must preserve applicable dataset
and row-level access restrictions.

### 8.11. Resource Management

Data Mart construction must run independently
from interactive dashboard requests.

Use PostgreSQL aggregation and indexing where possible.

Avoid loading unrestricted datasets into Pandas
or browser memory.

Analytical builds must respect configured:

- Runtime limits.
- Statement timeouts.
- Storage quotas.
- Concurrency limits.
- Memory limits.
- Retention policies.

Cleanup must not remove storage still referenced
by an active query or an eligible analytical build.

### 8.12. Incremental Processing

Full extraction remains the supported MVP baseline.

Incremental source extraction must remain disabled
until the producer and consumer agree on:

- Watermark semantics.
- Stable source row identifiers.
- Insert and update handling.
- Deleted source records.
- Duplicate prevention.
- Retry and recovery.
- Atomic checkpoint advancement.

Incremental Data Mart refresh is a separate
optimization and must preserve query correctness.

Full rebuild is the initial analytical refresh strategy.

### 8.13. Cross-PIC Responsibilities

PIC 1:

- Shared architecture and integration contracts.
- Analytical storage schema.
- Data Mart metadata and lifecycle.
- Analytical build services.
- OLAP optimization.
- Performance and integration testing.
- Shared security enforcement.

PIC 2:

- External connections.
- Source authorization.
- Credential encryption.
- Source extraction.
- Scheduling and extraction workers.
- Extraction run lifecycle.

PIC 3:

- Dataset metadata and versioning.
- Raw physical storage.
- Transformation and validation.
- Atomic dataset publication.
- Internal query engine.
- Query API and analytical service integration.

PIC 4:

- Dashboard and visualization.
- Query API consumption.
- Loading and error states.
- Data freshness indicators.
- Dashboard refresh without external extraction.
- Export through authorized internal queries.

### 8.14. Acceptance Testing

Required analytical integration scenarios:

- Successful Data Mart build.
- Failed build preserves validated dataset access.
- Query results match validated dataset results.
- Incompatible queries fall back to validated data.
- Stale builds cannot serve active-version queries.
- Concurrent builds remain consistent.
- Unauthorized analytical access is rejected.
- Cache entries cannot bypass authorization.
- Source database outage does not prevent dashboard
  access to previously published datasets.
- Dashboard refresh does not trigger extraction.
- Large datasets remain within resource limits.

Performance targets must be established using
measured benchmarks rather than assumed speedups.

### 8.15. Compatibility and Implementation Status

Existing API v1 endpoints and response contracts
remain unchanged.

No new public endpoint is introduced by this extension.

The mart schema is implemented as infrastructure.

Data Mart metadata, build services, OLAP optimization,
incremental processing, and cross-PIC integration
remain planned until implemented and tested.

Changes to shared interfaces require review by
the producer, consumer, and PIC 1 before merging.

## 9. Revised ETL Ownership

Revision date: 2026-12-03.

PIC 2 owns end-to-end ETL orchestration, scheduling,
execution, retry, recovery, and incremental extraction.

PIC 3 owns dataset metadata, dataset versioning,
physical storage, transformation, validation,
and atomic dataset publication services.

PIC 2 orchestrates the ETL pipeline using the
services provided by PIC 3.

PIC 1 owns shared integration contracts, security,
analytical storage, Data Mart, OLAP optimization,
and cross-module integration.

PIC 4 owns dashboard, visualization, and export.

No separate or duplicate ETL pipeline may be
implemented by PIC 1 or PIC 3.

This section supersedes conflicting ownership
assignments in earlier sections.

Existing API contracts, security rules, dataset
versioning, and atomic publication requirements
remain applicable.

Detailed service boundaries require cross-PIC review.