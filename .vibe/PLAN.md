# Mục tiêu
RC: bỏ code thừa, gom code lặp về helper dùng chung, bớt thời gian xử lý ở chỗ đo được là chậm. Màn hình, số liệu và API giữ nguyên.
Chủ sản phẩm yêu cầu 24/12/2026. Một PR. Merge: CHƯA có uỷ quyền, chờ chủ sản phẩm duyệt.

# Ngoài phạm vi
Tính năng mới, đổi giao diện, schema, client nguồn dữ liệu (trừ gộp hàm đọc thuộc tính trùng y hệt), viết lại module lớn,
các việc OPT đã cân nhắc và bỏ (gộp số đo trong SQL, Excel sổ CI, đọc số đo 30 ngày).
Khoảng 29 API giao diện không gọi: GIỮ (có tài liệu / test / công cụ ngoài có thể gọi), chỉ nêu trong báo cáo.

# Số đo gốc (main 4ffb421, PostgreSQL 16, 2,1 GB: ~1.300 VM, 940 nghìn dòng snapshot, 28.949 job, 900 thiết bị DC)
| Việc | Trước |
|---|---|
| `/api/inbox` dựng lại | 2.077 ms, 274 SQL |
| `/api/backup/offload` | 474 ms (`json.loads` 137.792 lần cho 22.961 image) |
| `/api/assets/dc` · `/suggestions` | 329 · 228 ms (một nửa ở `match_kind`) |
| Vòng 10 API nặng | 4.540–4.767 ms, trong đó bộ gom rác Python 688–1.018 ms, 2–3 lượt toàn bộ |

# Quyết định
- D1 `gc.set_threshold(50_000, 10, 10)` lúc khởi động (`main.lifespan`): mặc định 700 làm mỗi lượt gen 2 quét cả cache job / VM. Đo: 10 API
  4.540 → 3.806 ms, RSS 305 → 308 MB. Không `freeze` (không thêm lợi).
- D2 `dc_assets.match_kind`: so chuỗi con ` cụm ` trong ` văn bản ` đã chuẩn hoá (cùng nghĩa "chuỗi từ nguyên vẹn"), test so với cách cũ trên dữ liệu ngẫu nhiên.
- D3 `storage_units` của mỗi image parse một lần khi đọc catalog (`offload.copies` nhận chuỗi JSON hoặc danh sách đã parse); không thêm cache toàn cục.
- D4 Bộ nhớ `latest_runs` theo transaction không bị xoá khi SAVEPOINT đóng (mỗi nguồn Inbox là một SAVEPOINT nên đang mất tác dụng); commit / rollback thật vẫn xoá, rollback SAVEPOINT vẫn xoá.
- D5 `FastJSON` cho route GET trả dict lớn (≥ 130 KB): assets/dc, linkage, suggestions, dashboard/executive, dashboard/history, licensing/inventory, showback, contention,
  systems/mail-drafts, racks, correlation/findings, changes. Điều kiện: body JSON sau chuẩn hoá giống bản cũ từng byte ý nghĩa.
- D6 Chỉ gom hàm khi thân giống hệt về hành vi. Không gom `_audit` (khác ensure_ascii / commit), không đổi route / OpenAPI, không đổi chữ hiển thị.
- D7 Xoá code chỉ khi tên không xuất hiện ở nơi nào khác trong backend, frontend, scripts, k8s, tests, docs; không xoá cột DB.
- D8 Bỏ, không làm: flush từng sự cố mới ở `events/service.py` (1.720 INSERT chỉ ở lượt đầu tiên của kho trống; vòng thường 0), WeasyPrint (PDF 103 trang chạy ở tiến trình riêng,
  thời gian nằm trong thư viện), `retention.report` 0,5 s (trang admin hiếm mở).

# Tiêu chí hoàn thành
- [ ] `python -m pytest tests -q` đạt, không bớt test (3.645 đạt / 7 bỏ qua là mốc, cộng test mới)
- [ ] Mọi GET JSON của bộ đo: body chuẩn hoá trước = sau trên cùng DB
- [ ] Bảng đo trước / sau trong PR; pyflakes sạch file đã sửa; `gen_api_client.py` không sinh khác biệt
- [ ] CSS bị xoá: ảnh 1440 + 390 px trước = sau

# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| T-01 | Hiệu năng D1–D5 + test (Opus) | — | Cao | todo |
| T-02 | Code thừa Python / JS / CSS (Opus) | — | TB | todo |
| T-03 | Gom code lặp Python (Sonnet) | T-01 | TB | todo |
| T-04 | Gom code lặp JS (Sonnet) | T-02 | TB | todo |
