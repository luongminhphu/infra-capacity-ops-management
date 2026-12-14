# FX-T2: khối "Phân tích & đề xuất" trên trang Flex + PDF + Excel + tài liệu
## Mục tiêu
Hiển thị `source.analysis` (do FX-T1 trả trong `GET /api/flex` — xem `backend/app/flex/analyze.py`) trên trang Backup → Flex Appliance, trong PDF `report_flex.py` và Excel `excel_flex.py`, và mô tả trong `docs/huong-dan-chi-tiet.md` mục "Backup → Flex Appliance".
## Bối cảnh cần biết
- PLAN.md mục "PLAN FX-1" (D-FX-1…8), CHALLENGES "FX". Hợp đồng dữ liệu: `analysis = {nodes: [{node, nbuKey, mediaServers, groups:[{id, group, groupLabel, scope, jobs7, jobsPrev7, clients7, topCodes:[{code, desc, jobs}], peakDay, cause, confidence, evidence:[{kind, text, confidence}], level}], trend:{last7, prev7, direction up|flat|down|null, missingDays}, pools:[dòng storage_table + capturedAt], recommendations:[{level, title, action, why}]}], limits:[str]}` hoặc `null` (chưa ghép NetBackup → không vẽ khối).
- Không có tên client / VM trong khối → không cần cột IP (D-FX-8).
- Từ ngữ NB-F1: bằng chứng phần cứng KHÔNG được gọi là nguyên nhân. Nhãn độ tin cậy: `current_only` = "Theo trạng thái hiện tại", `code_only` = "Chỉ theo mã lỗi" (xem cách trang Chẩn đoán lỗi `frontend/js/views/backup_diagnose.js` hiện nhãn tin cậy và dùng lại hàm / nhãn nếu có).
- Quy tắc: 5, 6 (MASTER §4 / §6, 4 mức qua `uiPill` / glyph + nhãn, số qua `fmtNum` / `uiNumber`, không màu mới), 7 (escape mọi chuỗi: JS dùng helper escape sẵn có, Python `esc()`), 12 (dùng helper: `pdf_kit` `data_table` / `level_pill`, `excel_style` `_write_rows` …; CSS mới chỉ thêm ở CUỐI `frontend/css/modules.css`), 13 (không gọi `/api/` trực tiếp — trang đã có lời gọi lấy dữ liệu, không cần route mới).
- Skill: `web-layout` (chạy `scripts/run_demo.sh` + `scripts/ui_audit.js` ở 1440 và 390 px), `pdf-report`, `hsc-design-system`.
- Hook Impeccable chạy sau mỗi lần sửa file giao diện: lỗi thật thì sửa, không tắt hook.
## Phạm vi
- Được sửa: `frontend/js/views/backup_appliance.js`, cuối `frontend/css/modules.css`, `backend/app/report_flex.py`, `backend/app/excel_flex.py`, `docs/huong-dan-chi-tiet.md`, test PDF / Excel Flex sẵn có (`backend/tests/test_flex_report.py`) để kiểm mục mới.
- KHÔNG sửa: backend tính toán (`flex/analyze.py`, `flex/service.py`), route, schema, `.vibe/`.
## Yêu cầu chi tiết
1. Trang: một panel "Phân tích & đề xuất" cho mỗi nguồn, đặt sau khối Nhận định / trước sơ đồ chi tiết (chọn chỗ hợp lý theo `bkaBody`). Mỗi node: dòng xu hướng (7 ngày qua X job lỗi so với Y — Tăng / Ổn định / Giảm, hoặc "Chưa đủ dữ liệu: thiếu N ngày đồng bộ"), danh sách **Việc nên làm** (pill mức + tiêu đề + việc + lý do), bảng **Nhóm lỗi 14 ngày** (Nhóm · Phạm vi · 7 ngày · 7 ngày trước · Client · Mã chính · Nguyên nhân khả dĩ + nhãn tin cậy · nút/link "Ngày đỉnh" mở `#/backup/diagnose?day=<peakDay>` — kiểm `backup_diagnose.js` / `routes.js` xem tham số ngày đọc thế nào; nếu trang chưa đọc `day` từ query thì chỉ hiện ngày, không đoán), bằng chứng mở rộng được (`<details>`), bảng **Disk pool của node** (tên, % dùng, HWM, trạng thái, ngày tới HWM / ngày dự kiến). Cuối panel: `limits` dạng ghi chú nhỏ (`uiNote`). Rỗng: `uiEmpty` "Không có job lỗi trên media server của node trong 14 ngày".
2. 390 px: không cuộn ngang trang (bảng nằm trong vùng cuộn riêng như các bảng khác của trang).
3. PDF: thêm mục "Phân tích & đề xuất" cho mỗi nguồn (việc nên làm, nhóm lỗi, pool node, giới hạn) bằng `pdf_kit`; escape mọi chuỗi.
4. Excel: thêm sheet "Phân tích" (một dòng / nhóm lỗi: nguồn, node, nhóm, phạm vi, 7 ngày, 7 ngày trước, client, mã chính, nguyên nhân, tin cậy, ngày đỉnh) và sheet "Đề xuất" (nguồn, node, mức, việc, hành động, lý do) theo mẫu `_sheet` của file.
5. Tài liệu: thêm đoạn "Phân tích & đề xuất" vào mục Backup → Flex Appliance (cách đếm, luật xu hướng, NB-F1, giới hạn), và câu cuối mục xuất PDF / Excel nêu thêm phần mới.
6. Test: `test_flex_report.py` kiểm PDF HTML và Excel có mục / sheet mới với dữ liệu demo hoặc dữ liệu giả có `analysis`.
## Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests/test_flex_report.py tests/test_flex_service.py tests/test_flex_analyze.py tests/test_report_center.py tests/test_frontend_api_usage.py -q` pass (venv `/tmp/venv312`).
- [ ] `python -m pyflakes backend/app/report_flex.py backend/app/excel_flex.py` sạch.
- [ ] Chạy demo (`.claude/skills/web-layout/scripts/run_demo.sh`, cần FLEX demo bật — xem script / `.env.example` biến `FLEX_1_DEMO`) và `ui_audit.js` ở 1440 + 390 cho `#/backup/appliance`; lưu ảnh vào `.vibe/shots/fx-1440.png`, `.vibe/shots/fx-390.png`; báo kết quả audit.
## Ghi chú / bẫy
- `pools[].capturedAt` là datetime ISO trong JSON; `fill.daysToHwm` / `fill.dateHwm` có thể null.
- Demo: trend có thể `null` vì `BackupSyncRun` demo chưa đủ 14 ngày — hiển thị đúng nhánh "Chưa đủ dữ liệu", không sửa backend.
