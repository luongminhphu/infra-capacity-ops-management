# Review kiến trúc app + DB — chịu lỗi, phản hồi nhanh, cache (22/11/2026)

Phạm vi: backend FastAPI + SQLAlchemy / PostgreSQL 16, lịch poll + pod leader, manifest `k8s/`, frontend tĩnh.
Quy mô dùng để ước lượng: 5 vCenter, 3.000 VM, 200 host, 50.000 job backup / 30 ngày, poll 60 phút, 2 pod.

## 1. Đo thật (demo 206 VM, 1 pod)

| Kịch bản | Kết quả |
|---|---|
| Từng API đơn lẻ | 6–150 ms; `/api/inbox` lần đầu 150 ms, lần sau 15 ms (cache 60 s); `/api/reports/pdf` **2,9–3,2 s** |
| 4 PDF + 20 `/api/data/latest` cùng lúc | `/api/data/latest` từ 33 ms lên **p50 3 s / p95 5 s**: WeasyPrint chiếm GIL của cả process |
| 40 `/api/backup/summary` cùng lúc | **25 / 40 lỗi 500** `QueuePool limit of size 5 overflow 10 reached, connection timed out` |
| Tài nguyên tĩnh | `Cache-Control: no-cache` cho mọi file JS / CSS dù đã có `?v=` → ~60 request kiểm tra mỗi lần tải trang |

Ở 3.000 VM các con số tăng khoảng 15 lần (ước lượng): `get_latest_combined` 150–400 ms, `build_summary` 2–4 s và 100–200 MB,
`/api/inbox` khi hết cache 4–7 s.

## 2. Vấn đề, xếp theo mức ảnh hưởng

### A. Phản hồi chậm / sập khi tải đồng thời

1. **Pool kết nối DB mặc định (5 + 10) cho 40 luồng request + luồng lịch poll** (`database.py:8`). Mỗi lần đồng bộ giữ 2 kết nối
   (session + khoá advisory). Đã tái hiện lỗi 500 ở mục 1. Thiếu `connect_timeout`, keepalive, `statement_timeout`.
2. **PDF chạy ngay trong request, không giới hạn số lượng** (`report_pdf.html_to_pdf_bytes`): làm chậm mọi request khác của pod,
   nguy cơ OOM với giới hạn 512 Mi.
3. **`data_access.get_latest_combined` dựng lại ~3.200 object ORM ở ~35 chỗ gọi, không cache dùng chung.** Một lần tính Hộp việc
   gọi nó 6–7 lần; `build_summary` gọi 2 lần. Có 4 cache riêng (entities 30 s, vm_ip 60 s, inbox 60 s, owner scope 60 s) lệch nhau.
4. **Báo cáo backup nạp 35 ngày `BackupJob` dạng ORM đầy đủ (~58k dòng) mỗi lần gọi** (`analysis.load_inputs`), không cache trừ
   bản trong `entities`.
5. **Hộp việc tính riêng ở từng pod** (cache bộ nhớ 60 s) dù leader đã tính mỗi vòng; `invalidate()` chỉ xoá cache của pod hiện tại.
6. **Thẻ đối tượng tính kết quả toàn cục**: `_findings_for` dựng finding cho cả kho mỗi thẻ VM / host; `/api/health-score/entity`
   tính cả báo cáo cho một thẻ (trái quy tắc 12 “trang chi tiết đọc đúng một đối tượng”).
7. **Tài nguyên tĩnh luôn `no-cache`** và mã phiên bản tài nguyên (`_asset_version`) băm lại toàn bộ JS / CSS mỗi lần tải `index.html`.

### B. Chịu lỗi

8. **Một bước hậu đồng bộ treo làm dừng toàn bộ job nền mà leader vẫn giữ khoá** (`scheduler.py` các bước `cmdb`, `owners`, `dr`,
   `alerts`… không có hạn chót; DB không có `statement_timeout`). Readiness của leader thành 503 sau ~4 giờ nhưng liveness vẫn xanh,
   nên pod không bị khởi động lại và không nhả quyền leader.
9. **NetBackup và OME giữ transaction DB mở trong lúc gọi mạng** (`backup/collector.py:207-215`, `hardware/collector.py:159-161`);
   vCenter đã làm đúng (`db.rollback()` trước khi gọi). Hệ quả: chặn `CREATE INDEX CONCURRENTLY` khi rollout, giữ xmin của vacuum.
10. **Không có startupProbe** trong khi migration có thể lâu → pod mới bị liveness giết giữa chừng, rollout lặp crash.
11. **Hai pod có thể cùng chạy job chỉ dành cho leader** (dựng sổ CI, gán owner, sự kiện…) khi mất kết nối thoáng qua: chỉ cảnh báo,
    retention, báo cáo tháng và nhắc hạn có khoá liên pod.
12. **Không có TCP keepalive (client + PostgreSQL)**: node chết có thể giữ khoá leader ~2 giờ.
13. **Không retry nhất thời cho NetBackup / JsonClient** (Pure, NetApp, OME, GestióIP, Proxmox, Nutanix): một lần reset TCP làm nguồn
    “lỗi” suốt 60 phút.
14. **Manifest k8s**: `podAffinity` bắt buộc cùng node + PVC RWO + PDB `minAvailable: 1` làm `kubectl drain` treo; PostgreSQL một
    bản, không PDB; giới hạn 512 Mi / 1 CPU cho một process gánh cả web + lịch poll + PDF; không `preStop`.

### C. Cơ sở dữ liệu

15. **`vm_snapshots` (~13 triệu dòng / 6 tháng) thiếu index cho truy vấn theo `vm` / `instance_uuid`**: `itsm/link.appeared` chạy mỗi
    vòng poll quét cả bảng; `history.get_vm_changes` gom 2 lần trên toàn cửa sổ 12 tháng.
16. **`compliance_findings` ghi mỗi vòng poll nhưng không chỗ nào đọc** (mọi nơi tính lại trực tiếp) — 1–4 triệu dòng, 4 index.
17. **Tầng rollup metric**: với poll 60 phút, tầng giờ chép 1:1 dữ liệu thô; mỗi 55 phút cập nhật ~50k dòng qua ORM từng dòng.
18. **Index thừa trên bảng lớn** (cột đơn trùng tiền tố index ghép) làm tăng chi phí ghi mỗi vòng poll.
19. **`perf_buckets` gộp giữa 2 pod không an toàn** (`with_for_update` trên dòng chưa tồn tại → lỗi UNIQUE, mất cả lượt flush log).
20. **Xoá lớn không chia lô** (`events.purge`, `changes.purge`, `observability.purge_old`) và tìm `LIKE '%…%'` trên `audit_log.detail`.

Đã tốt, giữ nguyên: timeout mọi lời gọi vCenter, hạn chót + khoá riêng mỗi nguồn, ghi snapshot nguyên tử, cô lập lỗi từng bước / từng
provider Hộp việc (SAVEPOINT), outbox email giành trước khi gửi, liveness không phụ thuộc DB, migration dưới advisory lock, ghi hàng
loạt (bulk insert, diff theo tập), UNIQUE bảo đảm idempotent, retention cho mọi bảng lớn.

## 3. Thiết kế đề xuất

**Nguyên tắc:** không thêm hạ tầng mới (Redis…) khi PostgreSQL + cache trong process đủ dùng; cache **theo khoá dữ liệu** (id lần đồng
bộ mới nhất) thay vì chỉ theo thời gian, để 2 pod tự đồng bộ ngay khi có lần đồng bộ mới mà không cần kênh xoá cache.

```
            ┌──────── Web pods (N) ─────────┐        ┌── Worker (1, leader) ──┐
 request ─► │ cache L1 (process)             │        │ lịch poll + job nền     │
            │  khoá = latest run ids         │◄─ DB ─►│ ghi snapshot / sự kiện  │
            │ PDF: semaphore + thread pool   │        │ dựng bản tóm tắt (L2)   │
            └────────────────────────────────┘        └─────────────────────────┘
                     L2 = bảng PostgreSQL (Hộp việc, tóm tắt backup) dùng chung mọi pod
```

| Lớp | Nội dung | Thay cho |
|---|---|---|
| L1 `data_access.latest_snapshot()` | Cache trong process, khoá = bộ id lần đồng bộ mới nhất (1 truy vấn rẻ), single-flight; người gọi nhận bản chỉ đọc | 4 cache lệch nhau + ~35 lần dựng lại |
| L1 HTTP | `/api/data/latest` trả byte đã serialize + `ETag` theo id lần đồng bộ + bộ lọc owner → `304` khi không đổi | 84 ms encode + 2,2 MB mỗi lần |
| L2 `cache_entry` (PostgreSQL) | Hộp việc + tóm tắt backup 7 ngày do leader ghi sau mỗi vòng; pod đọc; xoá cache = xoá dòng (mọi pod thấy) | tính lại 4–7 s ở mỗi pod |
| Tĩnh | `max-age=31536000, immutable` khi có `?v=` / `vendor/`; `index.html` `no-cache`; mã phiên bản tính một lần | ~60 request kiểm tra / lần tải |

## 4. Kế hoạch theo giai đoạn

| Giai đoạn | Việc | Rủi ro | Lợi ích |
|---|---|---|---|
| **P1 — chống sập, nhỏ** | Pool cấu hình được (`DB_POOL_SIZE` 10, `pool_timeout` 10 s), `connect_timeout` + keepalive, `statement_timeout` / `idle_in_transaction_session_timeout`; semaphore PDF (mặc định 2); `db.rollback()` trước gọi mạng NBU / OME; startupProbe, `preStop`, `READINESS_REQUIRE_SCHEDULER=false`; leader nhả khoá khi vòng poll đứng; khoá liên pod cho từng bước job leader; cache tĩnh `immutable` | Thấp | Hết lỗi 500 khi tải đồng thời; rollout không crash; leader tự phục hồi |
| **P2 — cache** | L1 `latest_snapshot` (khoá theo id lần đồng bộ), dùng chung entities / vm_ip / footprint / inbox; ETag cho `/api/data/latest`; `load_inputs` chỉ chọn cột cần; findings + health-score theo một đối tượng | Trung bình | Trang chủ / Hộp việc / thẻ nhanh 5–10 lần ở quy mô lớn |
| **P3 — L2 dùng chung** | Bảng `cache_entry` cho Hộp việc + tóm tắt backup do leader ghi; retry GET một lần cho NBU / JsonClient | Trung bình | Không pod nào tính lại 4–7 s |
| **P4 — DB** | Index `vm_snapshots (vm, vcenter_key, captured_at)` + `(instance_uuid, captured_at)`; ngừng ghi `compliance_findings`; bỏ tầng giờ cho metric `vm` / `host`; `executemany_mode="values_plus_batch"`; sửa `perf_buckets` bằng `ON CONFLICT`; xoá lớn chia lô; autovacuum cho bảng “trạng thái mới nhất” | Thấp–trung bình | Giảm ghi mỗi vòng poll, truy vấn lịch sử từ giây xuống ms |
| **P5 — triển khai** | Tách Deployment web (`ENABLE_SCHEDULER=false`) và worker 1 bản; RAM 1–1,5 Gi; PVC RWX + anti-affinity ưu tiên; PDB cho PostgreSQL | Cần quyết định hạ tầng | Pod web không bị lịch poll / PDF làm chậm |

Trước khi xoá index / bảng: kiểm `pg_stat_user_indexes.idx_scan`, `pg_stat_user_tables` và `EXPLAIN (ANALYZE, BUFFERS)` trên dữ liệu
thật. Mọi thay đổi schema theo quy tắc 4 (chỉ thêm, hai pod cũ / mới chạy song song).

## 5. Đã làm (PR P1–P5)

- **P1**: pool / timeout / keepalive cấu hình được; `503` + `Retry-After` khi hết kết nối, giao diện gọi lại GET một lần;
  PDF trong tiến trình con có giới hạn; `rollback()` trước gọi mạng NBU / OME; leader nhả quyền khi vòng poll đứng;
  khoá liên pod cho từng bước job leader; cache tĩnh `immutable`.
- **P2**: dòng host / VM dựng một lần mỗi lần đồng bộ (`data_access._rows_of`); ETag cho `/api/data/latest`;
  `load_inputs` chọn cột; finding của thẻ đối tượng tính một lần mỗi bản chụp.
- **P3**: bảng `cache_entry` cho Hộp việc; cache job backup theo lần đồng bộ NetBackup; retry GET một lần (`shared/netretry.py`).
- **P4**: index `vm_snapshots (vm, vcenter_key, captured_at)` + `(instance_uuid, captured_at)`; ngừng ghi `compliance_findings`
  (bảng giữ lại cho pod cũ, retention vẫn xoá); xoá chia lô (`retention.delete_chunked`); autovacuum 2 % cho bảng trạng thái.
- **P5**: Deployment `ico-worker` (job nền) tách khỏi `ico-app` (web); startupProbe, `preStop`, PDB PostgreSQL.

Chưa làm:
- `/api/health-score/entity` vẫn tính cả báo cáo (rẻ, chỉ đọc sổ CI + sự kiện mở).
- `perf_buckets`: lần gộp đụng UNIQUE đã được đưa lại hàng đợi và gộp ở lượt sau, nên giữ nguyên.
- Bỏ tầng giờ của metric và xoá index thừa: cần `pg_stat_user_indexes` trên dữ liệu thật trước.

Làm thêm: HPA 2–6 pod web (`k8s/07-hpa.yaml`), ngân sách kết nối DB (web 6 + 6, worker 10 + 10, kiểm bằng
`tests/test_k8s_budget.py`), đếm đăng nhập sai dùng chung giữa pod (bảng `login_failure`).
PVC file chuyển sang Longhorn RWX (`ico-files-rwx`) + `podAntiAffinity` ưu tiên cho pod web; Job `k8s/migrate-files-rwx.yaml` chép dữ liệu một lần.
