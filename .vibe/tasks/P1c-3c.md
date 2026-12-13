# P1c-3c: Capacity › Phát hiện — split sẵn có → mẫu chuẩn (sheet điện thoại, `?code=`)
## Mục tiêu
Danh sách phát hiện (`frontend/js/views/capacity.js` `renderComplianceTable` / `cpRenderDetail` / `cpBind`, markup `frontend/index.html` `#complianceSplit` ~322) đã có list + khung nhưng < 1024 px chỉ cuộn tới khung, không có sheet, không ghi URL. Đưa về đúng mẫu chuẩn P1c như các trang đã làm ở P1c-3a (`hardware.js`, `ransomware.js`, `rollout.js`) và racks.js.
## Bối cảnh cần biết
- Đọc `.vibe/tasks/P1c-3a.md` (bối cảnh, helper, bẫy — áp dụng y nguyên), PLAN.md D3, D7, MASTER §6 "Đầu khung chi tiết + thanh hành động" và "Trang danh sách → chi tiết: một khung chung".
- Phát hiện tính ở frontend (`core.js`, quy tắc 3) — **không sửa** `core.js` / `capacity.py`, không đổi mã đối soát. Chỉ phần hiển thị.
- Mã đối soát (`f.code`) là khoá: link sâu `#/capacity/findings?code=<mã>` (kiểm path thật trong `routes.js`) — vd từ PDF tra ngược.
## Yêu cầu chi tiết
1. `#complianceSplit` thành `.hm-split.hm-sheet.cp-split` + `data-sel-param="code"`; khung có `uiSheetBar(...)` ("Về danh sách"); chọn dòng: `uiListSelect` + `uiSelHash({ code }, open)`; điện thoại mở `uiSheet(split, true)`; Esc / Back / nút đóng như chuẩn; vẽ lại (đổi bộ lọc, bật "mục thông tin") bọc `uiSheetKeep`. Vào trang ≥ 1024 px: `uiListPick` (dòng xấu nhất = dòng đầu); < 1024 px không tự mở; có `?code=` thì mở (điện thoại: sheet; `uiRevealSplit`).
2. D7: `?code=` của phát hiện bị lọc ẩn (bộ lọc loại / mức thông tin ẩn / cluster) → khung vẫn hiện phát hiện đó (tìm trong toàn bộ phát hiện chưa lọc), không dòng nào chọn, `uiOutOfList('data-cp-clear')` → "Xoá lọc" bỏ bộ lọc của trang (và bật mục thông tin nếu phát hiện là mức thông tin). Mã không tồn tại: khung `uiEmpty` ngắn, xoá `?code=`.
3. Đầu khung `uiDetailHead` (tiêu đề "loại: đối tượng", dòng phụ mã · cluster · vCenter, pill mức; mức "thông tin" dùng `uiTag`), nội dung bằng `uiDl` / `sp-h` thay `h2` / `h4` (MASTER: tiêu đề khung mức 3, mục nhỏ `div.sp-h`). VM: IP cạnh tên (quy tắc 9). `uiDetailActions`: "Mở thẻ host" / "Mở thẻ VM" (động từ, `uiEntityHref`), với host thêm "Kiểm tra trước thay đổi" nếu có route nhận host (kiểm `prechange.js` tham số — chỉ thêm nếu có sẵn).
4. Bỏ nhánh `matchMedia(...).matches → scrollIntoView` cũ trong `cpBind`.
5. `detail_audit.js`: thêm dòng cho trang này (path thật), selParam `code`, `outHash` tới một phát hiện mức thông tin (ẩn mặc định).
## Phạm vi
- Được sửa: `frontend/js/views/capacity.js` (chỉ phần Phát hiện), `frontend/index.html` (chỉ `#complianceSplit`), `frontend/css/modules.css` cuối file nếu cần, `.claude/skills/web-layout/scripts/detail_audit.js` (thêm dòng).
- KHÔNG sửa: `core.js`, `capacity.py`, backend, ui.js, view khác.
## Tiêu chí hoàn thành (dán output)
- [ ] `node --check frontend/js/views/capacity.js`
- [ ] `cd backend && /home/user/venv/bin/python -m pytest tests/test_frontend_markup.py tests/test_frontend_api_usage.py tests/test_frontend_links.py tests/test_frontend_navigation.py tests/test_capacity*.py -q -p no:warnings` pass.
- [ ] Demo cổng 8765 (`run_demo.sh` + `seed_demo.py`): `detail_audit.js --only '<hash>'` mọi cột pass (gồm (i)), không SKIP; chạy thêm toàn bộ một lần cuối.
- [ ] `ui_audit.js` 1440 + 390: 0 finding; ảnh `.vibe/shots/p1c3c-*`.
- [ ] Hook Impeccable không báo lỗi mới.
## Bẫy
Như P1c-3a. Thêm: `renderComplianceTable` được gọi lại mỗi lần dữ liệu / bộ lọc toàn cục đổi — không để nó ghi hash hay mở sheet (chỉ khi người dùng chọn). `cpBind` gắn một lần (`cpState.bound`).
