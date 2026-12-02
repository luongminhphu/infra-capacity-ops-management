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

# Gate 2 — IS-01 + IS-02 (Accepted hết → IS-02b)
- C-9 [Major] lucide subset cache immutable: thêm `?v=__ASSET_V__` cho script subset (index.html:18).
- C-10 [Major] tabsMode trùng điều hướng: chỉ nhóm không `label` (Trang chủ) dùng tabsMode; khi tabsMode ẩn `#pageTabs` (mọi khổ).
- C-11 [Major] focus sau popover tài khoản: ẩn popover trước khi handler nút chạy (capture) → focus về #btnAccount.
- C-12 [Minor] theme: `uiThemeToggleState()` sau `icoTheme.set` trong applyUserPrefs; observer data-theme gọi `renderActiveView` (bỏ 2 dòng tay ở core.js); nhãn nút / mục trong sheet ghi trạng thái hiện tại (Theo hệ thống / Sáng / Tối); theme-init comment sai + localStorage bị chặn vẫn đổi được trong phiên (biến tạm).
- C-13 [Minor] badge rail: giữ số (quyết định C-5) nhưng sửa phép cộng — Trang chủ = tổng việc mở; nhóm khác = tổng việc của entry trong nhóm (không cộng incidents vào "việc", không đếm Trang chủ); badge nhỏ đặt góc phải trên icon không đè; title = "N việc mở · mức xấu nhất".
- C-14 [Minor] <1024: `html{scroll-padding-top: topbar + strip}`; đệm đáy <640 đặt lên vùng chứa cả footer; bỏ `env(safe-area…)` hoặc thêm `viewport-fit=cover` (chọn thêm cover).
- C-15 [Minor] aria / link: rail `aria-current="true"`, #btnMore aria-current khi ở Hệ thống; click handler không preventDefault khi Ctrl/Cmd/chuột giữa; backdrop sheet chỉ khi bấm ngoài khung; thẻ đối tượng giữ nhóm hiện tại khi không có route khớp (không nháy Trang chủ).
- C-16 [Minor] code chết: xoá brand-divider (base.css:32, index.html:80, admin.js:23); đổi id sidebarBrandLogo/Mark → railBrandLogo/Mark (index.html, admin.js).
- A1 (popover, matchMedia) chấp nhận: Chrome 114+ / Firefox 125+ / Safari 17+; guard nhỏ `if (el.hidePopover)`.

# Gate 2 — IS-03 + IS-04 (Accepted hết → IS-03b, chạy sau IS-06)
- C-17 [Blocker] ô ngày không theo disabled / readOnly / required đặt sau render: đồng bộ sống ở gốc ui.js (override thuộc tính trên carrier hoặc MutationObserver thuộc tính → txt + btn).
- C-18 [Major] ngày gõ sai thành '' vẫn lưu: helper chung `uiDatesValid(root)` (focus + reportValidity ô sai đầu tiên, trả false) gọi đầu mọi handler lưu có ô ngày (spend_payment, config_audit, dc_assets, lifecycle, spend_plan, owner_portal, owners, sources, spend_capex, spend, spend_quote, solution); dr.js dùng helper thay #drOn-txt cứng.
- C-19 [Major] `--accent` tối = s2 #804CE6 chữ 3,4:1: tách `--accent` khỏi `--chart-s2` (accent tối giữ #8070F0 hoặc sáng hơn, ≥ 4,5 trên surface & surface-2), chạy lại contrast.py có cặp accent.
- C-20 [Minor] .th-sort trùng (components.css vs modules.css:606, marks.css:132): một luật duy nhất; kiểm mũi tên sort ở cột số.
- C-21 [Minor] observer bỏ sót node chính là input[data-date]: nâng cấp cả `n.matches(...)`.
- C-22 [Minor] lịch: giữ focus trên ‹ / › khi đổi tháng; kẹp focus trong min / max; grid có row / aria; preventDefault click vùng trống trong pop (label).
- C-23 [Minor] dòng chết backup.js:746; giá trị khởi tạo không đúng yyyy-mm-dd → slice(0,10) / xoá; không bắn change khi xoá dở (chỉ khi commit / blur).
- A2: s1 / s2 không phân biệt chỉ bằng màu — biểu đồ nhiều series giữ chú giải + "Xem bảng" (đã có); ghi chú vào MASTER §8.
