# P1c-1b: Gate 2 P1c-1 fixes
## Mục tiêu
Sửa các finding Gate 2 P1c-1 (CHALLENGES "Gate 2 P1c-1"): chặn chưa lưu đúng, script kiểm không pass giả.
## Phạm vi
Được sửa: frontend/js/ui.js, frontend/js/views/home.js (chỉ control giao việc), frontend/js/views/backup.js, frontend/css/modules.css (nếu cần), .claude/skills/web-layout/scripts/detail_audit.js.
## Yêu cầu
- F1: MỘT nguồn sự thật cho "chưa lưu" của sheet: dùng `uiDirty` (bỏ class `is-dirty` riêng, hoặc `uiMarkClean()` gỡ luôn class trên `.hm-detail`). Reset cờ khi sheet mở / chi tiết đổi sang dòng khác. Control lưu ngay (select giao việc `data-home-assign` ở home.js, và mọi control tương tự trong các sheet hiện có: incidents, racks, backup) gắn `data-nodirty` (hoặc tên thuộc tính `uiTrackDirty` đã hỗ trợ — kiểm ui.js) để không bật cờ. Nút / Esc / Back hỏi theo cùng một điều kiện.
- F2 detail_audit.js: (a) cuộn danh sách để `scrollTop > 0` rồi bấm một dòng đang thấy, yêu cầu scrollTop không đổi và hash có tham số chọn (nếu trang có); (b) sheet phải cao ≥ viewport và sau `goBack` URL không còn trạng thái sheet; (c) dirty thao tác cả `input`/`textarea`/`select` không có `data-nodirty`; in số trang chạy (c), fail nếu 0; thêm ca "lưu ngay (control data-nodirty) rồi Back → không hỏi" cho Inbox; `--only` không khớp trang nào → exit 1.
- F3 backup.js: chọn dòng ghi `{ sel: name, client: '' }` và đặt `st.lastQuery = location.hash` như `bkSyncUrl`.
- F4 backup.js: khi Client & RPO render lại lúc sheet đang mở (bkInvalidate), giữ `hm-open` + `dataset.sheetId` của split cũ (hoặc chỉ render lại chi tiết) để không mồ côi history.
- F5 ui.js popstate: nếu có `dialog[open]` (không phải `#spDialog` có `sheetId`) đè lên sheet `.hm-split.hm-open`, Back đóng dialog trên cùng (qua đường hỏi chưa lưu của nó) rồi `uiRestore()` giữ sheet.
- A1: kiểm 390 px: sửa + lưu một khoản Opex → chi tiết mở lại vẫn `ui-sheet-dlg` và Back đóng được; nếu handler `close` gỡ nhầm thì sửa (vd chỉ gỡ khi `dlg` không mở lại trong cùng tick).
- A2: xác nhận bằng ảnh 390 px `#spDialog.ui-sheet-dlg` toàn màn (luật CSS thắng shell / marks).
## Tiêu chí
- [ ] `node --check` js đã sửa; `cd backend && python -m pytest tests/test_frontend_markup.py tests/test_frontend_api_usage.py tests/test_frontend_links.py -q -p no:warnings` pass
- [ ] detail_audit.js (bản mới) trên 7 trang của P1c-1: pass, cột (c) chạy ở ≥ 2 trang; dán output
- [ ] ui_audit 1440 + 390 px 7 trang: 0 finding; ảnh `.vibe/shots/sheet-budgetopex-390.png` chụp lại sau sửa
## Bẫy
Không chạy git stash/checkout/commit, không in biến môi trường. Tắt demo server khi xong.
