# P-3b: Một kiểu tab + một thứ tự thanh công cụ danh sách ở Tài chính (H4)

## Mục tiêu
Critique H4 (Nhất quán) đang 2: "3 kiểu tab; 4 bố cục thanh công cụ". Xong task: mọi trang Tài chính dùng **một** kiểu tab (một component / một bộ class) và **một** thứ tự thanh công cụ danh sách.

## Bối cảnh cần biết
- PLAN.md D1 (helper chung), D2 (giữ hành vi PR #301), D4 (`ui_audit.js` 1440 + 390). Critique: `.impeccable/critique/2026-12-07T16-50-42Z__frontend-js-views-spend-js.md`.
- Nguồn thiết kế: `design-system/ico/MASTER.md` (tìm mục tab / segmented / toolbar). Tab cấp trang (menu con theo `js/routes.js` VIEWS) đã do vỏ app vẽ — không đổi.
- Quy tắc CLAUDE.md: 5, 6, 12 (CSS mới cuối `modules.css`; gỡ CSS không dùng; chụp trước / sau), 13.
- Skill: `web-layout`, `spend-module`.

## Phạm vi
- Được sửa: `frontend/js/views/spend*.js` **trừ** `spend_quote.js` và `spend_report.js` (biểu đồ vừa xong), `frontend/js/views/payments.js`, `frontend/css/modules.css`, `frontend/js/ui.js` nếu cần một helper tab chung.
- KHÔNG sửa: `spend_quote.js` (Giải pháp & báo giá — quyết định chủ sản phẩm), backend.

## Yêu cầu chi tiết
1. Kiểm kê (ghi vào báo cáo, dạng bảng ngắn): mọi điều khiển kiểu tab trong Tài chính (lọc trạng thái trên danh sách, chuyển chế độ xem như `bp-views` ở `spend_plan.js:143`, tab trong khung chi tiết, `rn-chip` ở `spend_renovation.js`…) — file:dòng, class, role, cách hiện trạng thái chọn; và mọi thanh công cụ danh sách (tìm, lọc, sắp xếp, nút tạo, xuất) — thứ tự hiện tại.
2. Chọn một kiểu tab đã có sẵn trong app (ưu tiên component đã dùng nhiều nhất / có trong MASTER), có `role="tablist"` / `role="tab"` / `aria-selected`, điều hướng ←/→ nếu helper chung đã hỗ trợ. Đổi các chỗ còn lại sang kiểu đó, giữ hành vi (state, uiPref, URL).
3. Một thứ tự thanh công cụ danh sách cho mọi danh sách Tài chính, đề xuất: [ô tìm] [bộ lọc / tab trạng thái] … [khoảng trống] … [nút phụ: Xuất / Nhập] [nút chính: Thêm …] ở phải. Nếu có helper dựng toolbar sẵn thì dùng nó, không thì một helper nhỏ trong `spend.js` dùng chung.
4. Gỡ CSS tab / toolbar không còn dùng (kiểm bằng grep).

## Tiêu chí hoàn thành
- [ ] `node --check` JS sửa; `cd backend && python -m pytest tests -q -k "frontend or spend or report_center"` pass.
- [ ] Chụp trước / sau các trang Tài chính có tab / toolbar ở 1440 + 390 (lưu ở `$S/p3b/`), báo đường dẫn.
- [ ] `ui_audit.js` các trang Tài chính 1440 + 390: hscroll 0, rowsOff 0, clipped 0.
- [ ] Grep: không còn class tab cũ trong `frontend/js/views/spend*.js` (trừ `spend_quote.js`) và `modules.css`.
- [ ] Tắt demo sau khi xong.

## Ghi chú / bẫy đã biết
- S = `/tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad`; demo: `.claude/skills/web-layout/scripts/run_demo.sh <cổng>` (vd 8841) + `backend/scripts/seed_spend.py --url`; mật khẩu đọc từ file `$S/demo_pass` trong script, không in ra.
- Bộ lọc tìm Opex lưu phía server (uiPref): test gõ vào ô tìm thì xoá lại sau.
- Hook Impeccable chạy sau mỗi lần sửa file giao diện: lỗi thật thì sửa.
- Không dùng `navigateTo(` / `history.*` trong view (test chặn).
