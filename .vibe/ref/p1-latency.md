# P1 — Spike đo độ trễ (12/12/2026)

Nguồn: script đo ở scratchpad (`bench/benchlib.py`, `pages.py`, `xlsxfix.py`, `jobfix.py`); không sửa `backend/` / `frontend/`.
Môi trường: SQLite tạm, TestClient, user admin, Python 3.13, WeasyPrint 70, 1 CPU container. Mọi nguồn ở chế độ DEMO:
vCenter (env) + NetBackup (env) + pure, netapp, ome, gestioip, sdp, sophos, zabbix, elastic, pmp, flex (thêm vào `data_sources`).

| Quy mô | Cách dựng | VM (snapshot) |
|---|---|---|
| Nền (x1) | 2 vCenter demo | 412 |
| x10 | 4 vCenter demo, `CLUSTER_PLAN` số host × 5 (vá trong script) | 3.350 |

Số ms = trung vị 3 lần gọi (route) hoặc 1 lần chạy (job), không có cProfile. Số trong cProfile chậm hơn 2–3 lần, chỉ dùng để chia tỷ lệ.

## 1. Job nền (một vòng đồng bộ tay, `anywhere=True`)

| Bước | x1 ms | x10 ms | Số SQL x10 | Ghi chú |
|---|---:|---:|---:|---|
| sync_everything (vòng đầu, deep) | 1.960 | 6.957 | 15.330 | các nguồn chạy song song; vc3 lỗi `database is locked` (do SQLite, không có trên PG) |
| sync_everything (vòng 2) | 1.076 | 5.428 | 5.497 | |
| — NetBackup demo | 1.943 | 4.819 | 62 | ~80 % là `dr/simulate.images` của **demo generator** (688 k slot), không có ở nguồn thật |
| cmdb + xcheck + owners | 415 | 3.443 | 2.078 | tăng tuyến tính (8,3× / 8,1× VM) |
| — cmdb (đo riêng) | — | 1.335 | 51 | 68 % ở `endpoint/match.match` (5 lần/vòng) |
| — xcheck (đo riêng) | — | 768 | 74 | ~40 % dựng 33 k đối tượng ORM |
| alerts (`inbox._compute` + sự kiện) | 486 | 1.383 | 1.736 (vòng đầu) / 605 | backup `analyze` 45 %, catalog growth 25 %, contention 20 % |
| dr, reviews, retention, metrics, score, kpi, tls | ≤ 77 | ≤ 473 | ≤ 93 | kpi x10 = 473 ms |

Kết luận: không job nào O(n²); mọi bước tăng gần tuyến tính theo số VM. Vòng poll chạy mỗi vài phút nên vài giây là chấp nhận được.

## 2. Route GET /api (226 route không tham số path; 200 → 200, 23 → 422 thiếu tham số, 3 → 404)

Top 25 chậm nhất ở x10 (x1 để so):

| # | Route | x1 ms | x10 ms | SQL | Loại |
|---:|---|---:|---:|---:|---|
| 1 | /api/lifecycle/report.pdf | 2.519 | 14.022 | 265* | PDF 37 trang |
| 2 | /api/backup/report/xlsx | 2.250 | 11.590 | 33 | Excel 250 k ô |
| 3 | /api/baseline/report.pdf | 1.872 | 10.629 | 5 | PDF 31 trang |
| 4 | /api/correlation/report.pdf | 2.134 | 8.738 | 14 | PDF 24 trang |
| 5 | /api/systems/report.pdf | 3.643 | 8.597 | 31 | PDF 28 trang |
| 6 | /api/hardware/report.pdf | 2.185 | 6.200 | 20 | PDF 17 trang |
| 7 | /api/monthly-report/report.pdf | 2.098 | 4.058 | 255 | 1,8 s dựng số + 1,9 s PDF |
| 8 | /api/agent-compliance/report-technical.pdf | 2.712 | 3.702 | 39 | PDF 9 trang |
| 9 | /api/ci/export.xlsx | 466 | 3.568 | 5 | Excel |
| 10 | /api/endpoint/report.pdf | 1.711 | 3.461 | 49 | PDF |
| 11 | /api/correlation/report.xlsx | 192 | 3.235 | 14 | Excel |
| 12 | /api/infra/report.pdf | 1.922 | 3.062 | 21 | PDF 7 trang |
| 13 | /api/licensing/summary.pdf | 921 | 2.469 | 57 | PDF |
| 14 | /api/reports/pdf | 1.742 | 2.393 | 36 | PDF 3 trang |
| 15 | /api/systems/report.xlsx | 244 | 2.329 | 32 | Excel |
| 16 | /api/backup/diagnose/report.pdf | 1.604 | 2.229 | 11 | PDF |
| 17 | /api/racks/report.pdf | 1.316 | 1.948 | 8 | PDF |
| 18 | /api/backup/report/pdf | 2.083 | 1.933 | 30 | PDF |
| 19 | /api/licensing/report/pdf | 1.634 | 1.738 | 12 | PDF |
| 20 | /api/dr/report.pdf | 1.388 | 1.715 | 14 | PDF |
| 21 | /api/itsm/annual/report.pdf | 1.550 | 1.631 | 43 | PDF |
| 22 | /api/agent-compliance/report-executive.pdf | 1.500 | 1.441 | 24 | PDF |
| 23 | /api/showback/report.pdf | 1.270 | 1.352 | 18 | PDF |
| 24 | /api/endpoint/report.xlsx | 108 | 1.338 | 41 | Excel |
| 25 | /api/incidents/report.pdf | 1.036 | 1.315 | 14 | PDF |

*265 câu SQL chỉ ở lần gọi trong vòng đo; khi cache đã nóng còn 13.

Route JSON (không phải file) chậm nhất ở x10: `monthly-report/weekly/preview` 838 ms (210 SQL), `backup/summary` 521, `systems/mail-drafts` 442,
`backup/offload` 463, `endpoint` 241, `dashboard/executive` 213, `licensing/summary` 199; còn lại < 150 ms. Lần gọi đầu (cache nguội) chậm hơn
rõ: `systems/coverage` 726 → 78, `baseline` 958 → 60, `changes` 818 → 52, `endpoint` 832 → 241.
Tổng 226 route: 48 s (x1) → 121 s (x10); 26 PDF chiếm ~85 %.

## 3. Phân tích top điểm nóng (cProfile + đếm SQL bằng `before_cursor_execute`)

| Điểm nóng | x10 ms | SQL | CPU Python | Render | Nguyên nhân |
|---|---:|---:|---:|---:|---|
| PDF lớn (lifecycle, baseline, correlation, systems, hardware) | 6–14 s | < 1 % | 1–8 % dựng HTML | **92–99 % WeasyPrint** | 17–37 trang, HTML 200–670 KB; WeasyPrint ~0,3 s/trang + ~0,8 s cố định |
| WeasyPrint chi phí cố định (PDF 3 trang) | ~1.000 | 0 | — | ~60 % là fontTools subset font Inter | thử `write_pdf(full_fonts=True)`: 1.018 → 582 ms nhưng file 75 KB → 788 KB |
| backup/report/xlsx | 7,9–11,6 s | < 1 % | ~75 % gán style từng ô | ~20 % lxml save | `excel_style._write_rows` gán `font` / `alignment` / `number_format` cho từng ô → openpyxl băm lại Font mỗi lần |
| ci/export.xlsx, correlation/report.xlsx | 2–3,5 s | < 1 % | ~85 % `_write_rows` | ~10 % | như trên |
| cmdb build | 1,3 s | 51 câu, không N+1 | ~70 % | — | `endpoint/match.match` gọi 5 lần, mỗi lần chuẩn hoá lại cả danh sách VM; `ipaddress.ip_address` qua `norm_ip` 157 k lần |
| xcheck | 0,8 s | 74 câu | ~40 % tạo ORM object | — | `index.load` tải 33 k dòng ORM đầy đủ (`HwDeviceState`, `HwDiskState`, `HwPartState`, `DcAsset`, `EpVmMatch`…) |
| alerts / inbox | 0,9–1,4 s | 605–1.736 | ~70 % | — | `backup.analysis.analyze` + `catalog_growth` (60 k `json.loads`) + `contention.report` mỗi vòng |
| weekly preview / monthly build | 0,8–1,8 s | 200–255 | — | — | gọi nhiều module tổng hợp, số SQL không tăng theo VM (không N+1) |

Đã thử vá ngay trong script (không sửa repo):

| Thử nghiệm | Trước | Sau | Tăng tốc |
|---|---:|---:|---:|
| `_write_rows` gán style lên ô mẫu một lần rồi `c._style = copy(p._style)` — backup xlsx | 8.473 | 4.778 | 1,8× |
| — ci/export.xlsx | 2.951 | 2.070 | 1,4× |
| — correlation/report.xlsx | 2.103 | 1.153 | 1,8× |
| `lru_cache(65536)` cho `identity.norm_ip` — cmdb | 1.335 | 939 | 1,4× |
| — alerts | 860 | 647 | 1,3× |
| WeasyPrint `full_fonts=True` — PDF 3 trang / 37 trang | 1.018 / 12.771 | 582 / 11.780 | 1,7× / 1,08× (file ×4–10) |

## 4. Đề xuất

| Ưu tiên | Việc | Lợi ước tính | Ghi chú |
|---|---|---|---|
| 1 | PDF: giới hạn bảng chi tiết (vd ≤ 200 dòng / bảng, câu “xem đủ trong Excel”) ở lifecycle, baseline, correlation, systems, hardware | 6–14 s → 2–3 s ở x10 | WeasyPrint tỷ lệ theo số trang; không có cách tăng tốc layout nào khác rẻ bằng |
| 2 | `excel_style._write_rows` (helper chung): ô mẫu + copy `_style`, tạo `Alignment` / `Font` một lần | 1,4–1,8× mọi Excel lớn | một chỗ sửa; nên thêm test so byte style |
| 3 | `cmdb/builder` + `endpoint/match`: chuẩn hoá danh sách VM (`_macs`/`_ips`/`_names`) một lần cho 5 lần gọi; `lru_cache` cho `norm_ip` | cmdb 1,3 → ~0,6 s | thuần Python, không cần Rust |
| 4 | `correlation/index.load`: đọc cột cần dùng bằng `db.query(cols…)` / `execute(select())` thay vì cả ORM object | xcheck −30–40 % | |
| 5 | `inbox._compute`: tái dùng kết quả `backup.analysis` / `catalog_growth` đã có trong cache của `backup/service` (route `backup/summary` cũng tính lại 0,5 s) | alerts −40 % | quy tắc 12 “không gọi lại hàm tổng hợp” |
| 6 | Hàng đợi PDF: giữ pool 2 worker; cân nhắc làm nóng pool khi khởi động (spawn + import WeasyPrint lần đầu) | lần gọi PDF đầu | |
| 7 | Index PostgreSQL | chưa đủ bằng chứng | SQL < 1 % thời gian mọi điểm nóng trên SQLite; cần đo `EXPLAIN ANALYZE` trên PG thật trước khi thêm index |

**Rust**: không có ứng viên đạt ngưỡng. Phần CPU thuần lớn nhất là WeasyPrint (layout trong thư viện, thay = viết lại ~30 mẫu báo cáo)
và openpyxl (thư viện). Logic của ICO (match, xcheck rules, analysis) đều < 1,5 s ở 3.350 VM và đã có cách sửa Python 1,4–2×.
Ứng viên duy nhất về hình thức là `dr/simulate.images` (vòng ngày × schedule, 688 k lần `vn_to_utc`; Rust ước ≥ 10×), nhưng ở đường thật
nó chỉ chạy trong demo generator và `/api/dr/simulate` cho một client — nên sửa thuật toán (tính slot theo schedule một lần, cộng ngày) trước.

## 5. Không đo được / giới hạn

- PostgreSQL thật, pool kết nối, độ trễ mạng tới vCenter / NBU thật (demo không có I/O mạng); số SQL đo trên SQLite.
- Tải đồng thời nhiều người dùng; RAM của worker PDF.
- POST / route có tham số path (`/api/dr/simulate`, thẻ đối tượng, chi tiết CI…), route cần query bắt buộc (23 route 422).
- Quy mô > 3.350 VM, NetBackup > 9 k job (demo NBU không tăng theo tham số); dữ liệu demo đồng đều hơn thực tế.
- Số ms dao động ±20 % giữa các lần chạy (máy dùng chung, 1 vòng đo).
