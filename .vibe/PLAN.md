# PLAN DB — Retention CSDL + cảnh báo dung lượng (22/12/2026)

> Bước DB **chưa** có uỷ quyền merge: PR chờ chủ SP duyệt. Yêu cầu chủ SP 20/12: "Review cấu trúc CSDL và thiết kế sao cho retention
> phù hợp để CSDL không phình quá to làm chậm, có cơ chế cảnh báo dữ liệu đầy hoặc lớn". Khảo sát main @ 89be852, code từ main @ 7109ac7.

## Mục tiêu
CSDL PostgreSQL của ICO giữ kích thước ổn định theo thời gian (không phình vô hạn), và admin được báo trước — qua Inbox
và kênh cảnh báo sẵn có — khi CSDL hoặc một bảng lớn bất thường, tăng nhanh, hoặc job dọn dữ liệu bị tụt lại.

## Hiện trạng (đã có, KHÔNG làm lại)
- Khung retention đầy đủ: `retention_policy.py` (15 loại, admin chỉnh ở Cài đặt → Lưu trữ dữ liệu, `app_settings retention.<key>`,
  ISO ≥ 12 tháng, xem trước số dòng sẽ xoá, nút *Dọn ngay*), `collectors/retention.py` (xoá theo lô, ngân sách 60 s, khoá
  `db_source_lock("job","retention")`, chỉ leader), `metrics.py` (thô 7 ngày → giờ 90 ngày → ngày 1095 ngày),
  `observability.purge_old` (app_logs / perf_buckets / job_runs / audit_log, mỗi 6 giờ), backup xoá ngay trong lượt đồng bộ
  (183 ngày), `_tune_autovacuum` cho bảng trạng thái nóng.
- Trang Lưu trữ dữ liệu đã hiện `databaseBytes` và `sizeBytes` theo loại — nhưng **không có cảnh báo** nào.

## Khoảng trống tìm thấy
| # | Vấn đề | Bằng chứng |
|---|---|---|
| K1 | **Lịch sử kiểm kê giữ nguyên độ mịn theo giờ suốt 6 tháng** — bảng lớn nhất | demo: +206 dòng `vm_snapshots`/lượt cho 206 VM; 437 B dữ liệu + 338 B index / dòng (SQLite). Giả định HSC ~3 000 VM, poll 60 phút: 3 000 × 24 × 183 ≈ **13 triệu dòng ≈ 10–14 GB** |
| K2 | `metric_rollups` theo giờ giữ 90 ngày | demo 552 chuỗi VM / 206 VM (contention, `PERF_MAX_VMS` 2 000). ~8 000 chuỗi × 24 × 90 ≈ **17 triệu dòng ≈ 4–5 GB**; theo ngày 1 095 ngày ≈ 8,8 triệu ≈ 2–3 GB |
| K3 | `ai_runs` và `report_archive` chỉ bị dọn khi admin bấm *Dọn ngay* (`purge_simple` chỉ gọi từ `run_now`), không có trong lượt dọn hằng ngày | `collectors/retention.py::purge_all` không gọi `purge_simple`. `report_archive` còn có trần 100 bản/người khi ghi; `ai_runs` thì không trần |
| K4 | `ep_alert` (cảnh báo Sophos, thêm theo con trỏ) **không có retention** | không có lệnh xoá nào trên `EpAlert` |
| K5 | Index thừa làm nặng ghi + tốn chỗ ở bảng lớn nhất | `vm_snapshots` có 7 index, trong đó `ix_vm_snapshots_vcenter_key` là tiền tố của `ix_vm_snapshots_vc_captured`, `ix_vm_snapshots_instance_uuid` là tiền tố của `ix_vm_snapshots_uuid_at`; `backup_jobs.ix_backup_jobs_nbu_key` là tiền tố của `ix_backup_jobs_nbu_start` và UNIQUE(nbu_key, job_id); `snapshot_runs.ix_snapshot_runs_vcenter_key` là tiền tố của `ix_snapshot_runs_latest` |
| K6 | Không có cảnh báo khi CSDL / bảng lớn, tăng nhanh, hay khi job dọn thất bại / chạy không xong nhiều ngày | không có nguồn Inbox / quy tắc cảnh báo nào về CSDL |
| K7 | CI `retired` trong sổ CI không bao giờ xoá (theo thiết kế G1) | tăng chậm theo vòng đời VM; **không làm lần này** (xem Hoãn) |

Bảng trạng thái "thay theo nguồn" (`*_state`, `ipam_*`, `net_iface`, `std_agent_host`…) không tăng theo thời gian — không cần retention.
`backup_image` bị chặn bởi chính hạn image của NetBackup. `ops_incident` giữ mãi theo quyết định G5 (nhỏ).

Manifest `k8s/03-postgres.yaml`: PVC riêng `pgdata-ico-postgres-0`, Longhorn **20Gi** (gồm cả WAL) — mặc định D6 có thể đọc sẵn 20 GiB làm dung lượng volume nếu admin chưa khai.

Ước lượng ban đầu (17–22 GB, giả định 3 000 VM) đã thay bằng số đo T-00 dưới đây.

## Kết quả T-00 (HSC, 22/12/2026)
- PVC riêng `pgdata-ico-postgres-0` 20Gi (df: 19,5G, dùng 2,4G = 12 %), WAL 176 MB. `pg_database_size` 2 221 MB. Chưa có override `retention.*`.
- Lần đọc đầu 11/11 (41 ngày), ~25 lần đọc/ngày/nguồn, 4 nguồn vCenter (`prod` 686, `uat` 554, `infra` 61, `dr` 48 VM ≈ 1 350 VM).
- Lớn nhất: `metric_rollups` 893 MB (hour 2,97 tr dòng, day 130 nghìn, từ 18/11 ≈ 3 600 chuỗi), `vm_snapshots` 838 MB (1,39 tr dòng),
  `metric_points` 238 MB (7 ngày, ổn định), `compliance_findings` 117 MB, `host_snapshots` 20 MB; còn lại < 12 MB/bảng.
- 4 index định bỏ ở D5 tổng ≈ 35 MB → D5 giữ **Hoãn**, không làm.
- Dự phóng trạng thái ổn định, giữ cấu hình hiện tại: vm_snapshots ~3,7 GB (183 ngày) + compliance_findings ~0,5 GB + rollup giờ 90 ngày ~2,3 GB
  + rollup ngày 1 095 ngày ~1,2 GB (đạt sau 3 năm) + metric_points 0,24 GB ≈ **8 GB (~40 % volume)**, chạm khoảng tháng 5/2027.
- Sau plan (thưa 4 lần đọc/ngày + giờ 45 ngày): vm_snapshots ~0,85 GB + findings ~0,12 GB + giờ ~1,1 GB + ngày ~1,2 GB + điểm thô 0,24 GB ≈ **3,6 GB (~18 %)**.
- Không gấp: tốc độ hiện ~54 MB/ngày, chưa có nguy cơ đầy. Mặc định cảnh báo D6 dùng dung lượng volume 20 GiB.

## Ngoài phạm vi
- Không đổi giá trị retention của loại bằng chứng ISO (sự kiện, nhật ký thay đổi, đối soát, audit).
- Không `VACUUM FULL` / `pg_repack` tự động (khoá bảng). Chỉ hướng dẫn chạy tay trong cửa sổ bảo trì.
- Không partition bảng (chưa cần ở quy mô này; xoá theo lô + autovacuum đủ).
- Không đọc dung lượng đĩa của máy chủ PostgreSQL (PG không cho biết; ICO không SSH). Dung lượng volume do admin khai.
- Không xoá CI retired (K7).

## Ràng buộc & quyết định (sau Gate 1, xem CHALLENGES.md)
- D1 (K1, sửa theo F1/F2/F8): **Thưa lịch sử kiểm kê theo khung 6 giờ**: lần đọc cũ hơn mốc *đầu ngày VN* của (hôm nay − `snapshots_full_days`)
  (mặc định **14 ngày**) chỉ giữ **lần đọc tốt đầu tiên trong mỗi khung 6 giờ VN** (00–06, 06–12, 12–18, 18–24) cho mỗi
  (vcenter_key, source) → tối đa 4 run/ngày, có cả giờ làm việc (giữ đúng hệ số *dùng thật* của Kế hoạch năm sau ở mức mẫu 6 giờ).
  Chia khung theo `snapshot_runs.started_at` (C-12: run không có `captured_at`; lệch tối đa = thời gian thu thập); chọn run bằng Python từ danh sách run (không hàm ngày riêng dialect).
  Xoá cả run; luôn giữ run tốt mới nhất mỗi nguồn; **không thưa run nhập tay** (`source='import'`); `SNAPSHOT_RETENTION_MONTHS=0`
  tắt cả thưa. *Xem trước* (`scan`) gọi cùng hàm chọn run và cùng mốc đầu ngày VN với purge (C-13). Loại retention mới `snapshots_full` (ngày, mặc định env
  `SNAPSHOT_FULL_DAYS` = 14, **0 = không thưa**, min 0, max 60) — để chủ SP tắt trước khi deploy (đặt env 0) hoặc sau (Cài đặt).
  **Lượt dọn đầu tại HSC** (đo 22/12, dữ liệu từ 11/11): xoá ~21/25 run của mọi ngày cũ hơn 14 ngày ≈ 0,77 triệu / 1,39 triệu dòng
  `vm_snapshots` (~55 %) + tỉ lệ tương tự ở `compliance_findings` / `host_snapshots` / `cluster_aggregates`; mỗi ngày deploy trễ thêm ≈ +28 nghìn dòng.
  Theo ngân sách 60 s / lượt nên có thể trải qua vài vòng poll (`more`).
  Chấp nhận + ghi tài liệu: chấm *lúc bàn giao* (fulfil / X07) và mốc *xuất hiện* của VM cũ hơn 14 ngày chỉ chính xác theo khung 6 giờ;
  lịch sử lần đọc lỗi cũ hơn 14 ngày bị xoá. **Bật mặc định (chủ sản phẩm chọn trên thẻ, 20/12/2026).**
- D2 (K2, sửa theo F3/F4): mặc định `metrics_hourly` **90 → 45 ngày**, tối thiểu 35 (không chạm mép cửa sổ dự báo 30 ngày).
  `purge_metrics` dùng ngân sách thời gian + `more` như `purge_snapshots` để lần đầu không giữ vòng poll. Thêm test `_tier` 30 ngày có lỗ.
  **Chủ sản phẩm chọn 45 ngày (thẻ, 20/12/2026).**
- D3 (K3, sửa theo F9): chỉ `report_archive` vào lượt dọn hằng ngày (`ai_runs` đã được `ai_platform.alert_if_needed` dọn). Ghi PR:
  lượt tự động đầu xoá PDF Kho báo cáo > 400 ngày.
- D4 (K4): loại retention `ep_alert` (tháng, mặc định 13, min 1, max 120).
- D5 (K5): **Hoãn** (F5) — chỉ làm khi T-00 cho thấy 4 index > 1 GB; khi làm phải có guard index thay thế `indisvalid`.
- D6 (K6, sửa theo F6/F7/F10): Nguồn Inbox `database` ("Cơ sở dữ liệu"), `role="admin"`, `alert_rules` mặc định bật, mức tối thiểu `warn`.
  - Đo: bước riêng `dbsize` (cổng 1 lần/ngày, chạy TRƯỚC `retention`, leader, `jobruns.timed`), dùng lại `retention_policy._sizes` +
    `_limit_time`; ghi `metrics` kind `db`: total + top 15 bảng × (`bytes`, `dead`); Inbox chỉ đọc số đã lưu, không hỏi `pg_stat`.
  - Mục Inbox:
    1. Tổng CSDL / dung lượng volume admin khai: THEO DÕI 70 % · CẢNH BÁO 80 % · VƯỢT NGƯỠNG 90 %; mức VƯỢT NGƯỠNG có `alert_key`
       riêng `db|total|crit` để chắc chắn gửi lại lần cuối. Chưa khai volume → mục THEO DÕI "chưa khai dung lượng volume", không ngưỡng GB.
    2. Dự báo chạm 90 % volume trong < 30 ngày → CẢNH BÁO; < 90 ngày → THEO DÕI (≥ 7 điểm ngày).
    3. Bảng tăng > 50 % trong 7 ngày (và > 500 MB) → THEO DÕI, kèm loại retention liên quan.
    4. "Autovacuum chậm": dead > 20 % và > 1 triệu dòng chết, kéo dài ≥ 3 lần đo → THEO DÕI.
    5. Job `retention` / `metrics` không có lần `ok` trong 48 giờ, hoặc mọi lần `ok` trong 72 giờ đều `more = 1` → CẢNH BÁO.
  - Nội dung mục nói rõ: dung lượng file chỉ giảm sau `VACUUM FULL` / `pg_repack` chạy tay.
  - Ngưỡng ở `app_settings` khoá `retention.alert.*` (đã nằm trong sao lưu cấu hình). Chạy lại test MCP / Hỏi ICO (enum SOURCES đổi).
- D7: Không bảng mới, không cột mới, không đổi index.
- D8 (sau T-00): CSDL HSC dừng ở ~8 GB nếu không làm gì — không gấp. Thưa (D1) xoá dữ liệu không lấy lại được và chủ SP chọn bật
  trước khi có số đo → PR + báo cáo nêu rõ số dòng lượt đầu xoá và cách tắt (C-11): (a) chắc nhất, không cần restart:
  `INSERT INTO app_settings(key, value) VALUES ('retention.snapshots_full', '0')` trước khi merge (code cũ bỏ qua khoá lạ);
  (b) `SNAPSHOT_FULL_DAYS: "0"` vào ConfigMap **thật** trước khi **merge** (image `:latest`, pod restart là kéo code mới; lượt dọn chạy ngay vòng poll đầu).
  Thêm `SNAPSHOT_FULL_DAYS: "14"` tường minh vào `k8s/01-configmap.yaml` + `.env.example`; test env 0 → `values()["snapshots_full"] == 0`.
- D9 (sau T-00): dung lượng volume mặc định đọc env `DB_VOLUME_GB` (GiB dùng được, đã trừ chỗ cho WAL; ConfigMap mẫu `"19"` + comment "số GiB, không đơn vị"; field kiểu str parse khoan dung — rỗng / sai dạng = chưa khai, không crash; C-14),
  admin ghi đè ở Cài đặt; không có cả hai → mục THEO DÕI "chưa khai dung lượng volume".
- D2 lượt đầu tại HSC: rollup giờ bắt đầu 18/11 → lúc deploy chưa có gì cũ hơn 45 ngày (đến ~2/1/2027 mới bắt đầu xoá, mỗi ngày ~87 nghìn dòng).

## Tiêu chí hoàn thành (kiểm chứng được)
- [x] T-00 có số thật của HSC (22/12).
- [ ] Test `purge_snapshots`: 2 nguồn × 30 ngày × 24 run → mỗi nguồn còn 14×24 + 16×4 run (mốc đầu ngày VN); run tốt mới nhất giữ; run `import` giữ; run lỗi cũ xoá; run 23:30 UTC thuộc khung 06–12 ngày VN hôm sau; `months=0` hoặc `snapshots_full=0` không thưa.
- [ ] Test `annual.fulfilment_items` trước / sau thưa với số cụ thể (lệch ≤ ngưỡng ghi trong test).
- [ ] Test `_tier` cửa sổ 30 ngày, hourly 45 ngày, có lỗ 3 giờ → luôn `hour`; `purge_metrics` dừng theo ngân sách và báo `more`.
- [ ] Test `purge_all` xoá `report_archive` / `ep_alert` quá hạn.
- [ ] Test inbox `database` 5 điều kiện với số cụ thể (volume 100 GB, DB 91 GB → `crit` + key `db|total|crit`); SQLite → không mục.
- [ ] `test_report_center`, `test_api_catalog`, `test_frontend_api_usage`, `test_owner_access`, test MCP pass; `pytest tests -q` pass; pyflakes; `ui_audit.js` 1440 + 390.

## Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| T-00 | Đo kích thước thật trên PG của HSC (chỉ đọc) | — | Thấp | done 22/12 |
| T-01 | D1 thưa lịch sử kiểm kê theo khung 6 giờ + loại `snapshots_full` (0 = tắt) + test | — | **Cao** | done 22/12 |
| T-02 | D2 + D3 + D4 + test | — | **Cao** | done 22/12 |
| T-03 | D6 + D9 backend: bước `dbsize`, metrics `db`, nguồn Inbox `database`, `alert_rules`, API ngưỡng (admin) + gen_api_client + test | — | **Cao** | done 22/12 |
| T-04 | D6 frontend (+ C-15: `snapshots_full` = 0 hiện "Không thưa"): khung "Cảnh báo dung lượng" + biểu đồ trên Lưu trữ dữ liệu; `docs/huong-dan-chi-tiet.md` (gồm VACUUM FULL tay) | T-03 | TB | done 22/12 |

Một PR "DB: Retention CSDL và cảnh báo dung lượng". Gate 2 sau T-01, T-02, T-03.

## Hoãn
- D5 bỏ 4 index thừa (F5) — T-00: tổng ≈ 35 MB → không làm; xem lại khi 4 index > 1 GB, cần guard `indisvalid` + bọc lỗi từng index.
- K7 xoá CI `retired` quá N tháng (cần xem lại liên kết `ci_id` ở change_log / ops_event / ip_binding — khi số CI retired > 20 % CI).
- Partition `vm_snapshots` / `metric_rollups` theo tháng — khi một bảng > 50 GB dù đã thưa.
- Giữ chuỗi `metric_rollups` ngày của VM ngắn hơn cluster / datastore (400 vs 1 095 ngày) — T-00: daily dự phóng ~1,2 GB sau 3 năm → không làm; khi daily > 3 GB.
