# Gate 1 — style infra-ops
## C-1 [Blocker] "system" không lưu được — Accepted → IS-01: `routers/home.py::_clean_prefs` nhận `system` + test test_home.py.
## C-2 [Blocker] theme chỉ bằng CSS hỏng observer / chartPalette — Accepted: `js/theme-init.js` trong <head> luôn đặt `data-theme` = theme thực tế (lựa chọn đã lưu > matchMedia), nghe `change` khi system; CSS giữ 2 khối `[data-theme]`, không dùng `light-dark()`; `uiTheme()` đọc attribute. Bỏ yêu cầu chạy không JS.
## C-3 [Major] 3 mức xấu sát nhau — Quyết định chủ sản phẩm (02/12): THEO DÕI giữ amber vàng ICO, AN TOÀN / VƯỢT NGƯỠNG lấy xanh lá / đỏ infra-ops, CẢNH BÁO cam; giữ nấc pill hiện có, chỉ đổi bo góc; series-2 đổi hue khác cam.
## C-4 [Major] ánh xạ đủ token — Accepted → IS-01 brief: bảng ánh xạ mọi token ngữ nghĩa; `--btn-primary-fg` theo theme (tối = #0B1120); `--status-crit-solid` giữ đỏ đậm; script tương phản theo cặp nền–chữ thật.
## C-5 [Major] rail theo nhóm — Quyết định chủ sản phẩm: menu con luôn hiện (Trang chủ có menu con = tab của nó), điện thoại 5 ô + "Thêm"; badge gộp trên icon nhóm; thẻ đối tượng / 404 mở nhóm của `from.entry` hoặc không nhóm; icon nhóm thêm `icon:` sau `label` (không đổi regex test) + build lại lucide subset; Owner portal vào danh sách audit.
## C-6 [Major] cột hẹp hơn 56 px — Accepted: audit thêm 1280 + 1024; brief IS-02 ghi z-index và đệm đáy cho sheet / dialog / toast (thanh tab đáy + safe-area).
## C-7 [Major] 32 ô ngày đổi `.value` — Accepted → IS-03: ô ẩn mang id + ISO, ô hiển thị không id; tự kiểm min / max / required; lịch trong ui.js; commit riêng; `datetime-local` / `month` giữ nguyên (ngoài phạm vi).
## C-8 [Minor] — Accepted: IS-03 / IS-04 phụ thuộc IS-02; ui_audit 2 theme sau mỗi commit IS-01 / IS-02; font hard-code ui.js:562/585, preload index.html:8-9, tài liệu ngoài frontend; bỏ mục dialog native (đã có); thang chữ: chủ sản phẩm chọn 14 px như infra-ops, ô nhập ≤ 640 px giữ 16 px.
## Q4: người đã lưu theme giữ lựa chọn (chủ sản phẩm).
