# P1c-2i: Gate 2 cuối P1c-2 (PASS WITH CONCERNS) — sửa trước PR
Nguồn: Gate 2 cuối (CHALLENGES "Gate 2 cuối P1c-2"). Phạm vi: ui.js, modules.css, views {dc_assets,xcheck,spend_plan,spend_quote,incidents,racks,infra,contention,dr,backup_appliance}.js, backend/app/correlation/service.py + excel_xcheck.py + test, detail_audit.js.
## Yêu cầu
1. F1 [Major]: lớp mới `.ui-more` (modules.css:~1829-1832, dc_assets.js:~118 `<details class="ui-more">`) trùng `uiMoreMenu` (ui.js:~454) → đổi tên lớp mới (vd `ui-listbar-more`), kiểm menu "⋯" ở Opex / hợp đồng / đợt thanh toán hiện đúng hàng và gõ phím trong "Lọc thêm" DC không ném lỗi.
2. F2 [Major]: sheet điện thoại Kế hoạch / NCC đóng thì không được tải lại trang. Theo cơ chế `.hm-split`: ghi tham số chọn TRƯỚC khi `uiPaneOrDialog` push entry (hai entry cùng URL), đóng sheet xoá tham số bằng replaceState (khai tham số cho `#spDialog`, tương tự `data-sel-param`). detail_audit thêm kiểm: đóng sheet → scrollY không đổi và không render lại trang (đếm bằng một cờ / MutationObserver trên mount).
3. F3: `_evidence_ips` chỉ gắn IP cho dòng có source Ảo hoá / NetBackup (không Sophos `guest`); khớp theo vCenter khi bằng chứng có; test thêm ca Sophos; Excel đối soát in IP cạnh VM.
4. F4: xcheck reset `xcState.deep` ở cả hai nhánh cuối `xcDraw`.
5. F5: closure `uiSheetKeep` kiểm lại `history.state.uiSheet === id` trước khi mở / back; incidents nhánh catch và racks nhánh error gọi `keep()`.
6. F6: Trước / Sau chỉ vẽ / bật khi sheet thuộc danh sách của trang đang mở và đối tượng đang mở là dòng đang chọn; không thì ẩn. Trước / Sau trên sheet có chữ đang gõ: hỏi trước khi bỏ (`uiMayLeave`) như đóng sheet.
7. F7: handler `close` của `#spDialog` chỉ trả focus về dòng khi dialog vừa đóng là sheet (`ui-sheet-dlg` / có `_ret`).
8. F8 (quy tắc 12): xoá `.sp-filters .sp-filter-note`, lớp `ui-listpage` / `bp-cfg` không dùng (hoặc dùng); một helper sắp "mức xấu trước" trong ui.js thay 6 bản chép; lambda `sel(...)` chung cho dc / xcheck (helper nhỏ trong ui.js hoặc dùng `uiListBar`); link sâu infra không gọi `infraSelect` hai lần; điện thoại không tải chi tiết khi sheet đóng.
9. Q1 (Opus chốt): DC — hơn 50 % thiết bị (không tính đã thanh lý) `noData` → kết luận THEO DÕI; còn lại theo các thiết bị khác + câu chú thích. Bộ lọc "AN TOÀN" không liệt kê dòng noData (noData là nhóm "Chưa đủ dữ liệu" riêng nếu bộ lọc trạng thái có).
## Tiêu chí hoàn thành
- [ ] node --check; `python -m pytest tests/test_frontend_*.py tests/test_report_center.py tests/test_api_catalog.py tests/test_correlation_api.py tests/test_dc_assets.py -q` pass; check_api_usage OK; pyflakes file .py đã sửa.
- [ ] detail_audit (chạy nền, ~3 phút) toàn bộ PAGES pass kể cả kiểm mới của F2; ui_audit 1440 + 390 = 0 — SAU chỉnh cuối, dán output.
## Bẫy
Demo riêng cổng ≠ 8770; không đổi theme qua prefs; không git stash/checkout/commit, không in biến môi trường; tắt demo của bạn.
