# P-4b: Bố cục Tài chính — bảng không cắt, ≤ 4 nút một hàng, sheet ≤ 2 hàng nút, thẻ lồng, heading, dòng dài (H8)

## Mục tiêu
Critique H8 + detector: không còn bảng bị cắt cột ở 1440, không hàng nút nào quá 4 nút, sheet điện thoại ≤ 2 hàng nút, không thẻ lồng thẻ, không nhảy cấp heading, không dòng chữ quá dài / chữ đứng một mình.

## Bối cảnh cần biết
- PLAN.md D1, D4. Critique `.impeccable/critique/2026-12-07T16-50-42Z__frontend-js-views-spend-js.md`:
  - bảng NCC (Tổng quan ngân sách, cột Capex bị cắt ở 1440) và bảng hạng mục Capex bị cắt;
  - thanh hành động Capex 2 hàng ở 1440; sheet 390 có 3 hàng nút;
  - placeholder ô tìm bị cắt;
  - detector: nested card `pay-item` / `db-item` (P3), straggler `dd` ở Tờ trình (P3), skipped-heading h2→h4 chi tiết Opex 390 (P3), line-length hộp thoại Nhập Excel (P3).
- Quản lý dự án (`spend_renovation.js`) có 5 nút trong `panel-head` (Excel danh mục, Nhóm chi phí, Nhập lịch sử, Dự án IT mới, Cải tạo mới) → ≤ 4: gom nút phụ vào menu "Khác" sẵn có của app nếu có helper (grep `Khác ▾` / menu popover trong `ui.js` / `spend.js`), nút chính đứng cuối bên phải.
- Quy tắc CLAUDE.md 6 (MASTER §6 form/nhãn), 9 (VM kèm IP — không liên quan), 12 (CSS cuối `modules.css`, không file vá; gỡ CSS không dùng; chụp trước / sau). Skill `web-layout` (`ui_audit.js`), `impeccable` (detector `scripts/impeccable detect`).

## Phạm vi
- Được sửa: `frontend/js/views/spend*.js` (TRỪ `spend_quote.js`), `payments.js`, `frontend/css/modules.css`, `frontend/css/marks.css` (chỉ khi phải đè shell / marks), `frontend/js/ui.js` chỉ cho helper chung nhỏ.
- `spend_report.js`: chỉ được sửa bảng NCC (cột bị cắt) — không đổi biểu đồ.
- KHÔNG sửa: `spend_quote.js`, backend, token / font (`tokens.css`).

## Yêu cầu chi tiết
1. Bảng NCC (Tổng quan) và bảng hạng mục Capex: ở 1440 hiện đủ cột không cắt (bớt cột phụ thành dòng phụ, hoặc `table-scroll` có bóng cuộn rõ — ưu tiên bớt cột). 390: cuộn trong khung, không cuộn trang.
2. Mọi hàng nút Tài chính ≤ 4 nút thấy được; phần dư vào menu phụ dùng chung. Sheet chi tiết 390 ≤ 2 hàng nút.
3. Placeholder ô tìm không bị cắt ở 390 (rút chữ, nhãn trên ô đã có).
4. Thẻ lồng thẻ `pay-item` / `db-item`: bỏ viền / nền của lớp trong (dùng danh sách có vạch chia), không đổi dữ liệu.
5. Heading: chi tiết Opex 390 không nhảy h2 → h4; dùng đúng cấp (hoặc `role="heading" aria-level` khớp).
6. Dòng dài: hộp thoại Nhập Excel `max-width` ~ 70ch cho đoạn chữ; straggler `dd` ở Tờ trình — `text-wrap: pretty` / `balance` theo MASTER nếu đã dùng ở chỗ khác.
7. Kiểm tĩnh: thêm vào `backend/tests/test_frontend_navigation.py` (hoặc file test frontend gần nhất) một test nhỏ đếm nút trong các `panel-head` / toolbar tĩnh nếu làm được bằng regex đơn giản; không được thì ghi lý do trong báo cáo.

## Tiêu chí hoàn thành
- [ ] `node --check` JS sửa; `cd backend && python -m pytest tests -q -k "frontend or spend or report_center"` pass.
- [ ] `ui_audit.js` 1440 + 390 mọi trang Tài chính (budget, budget/opex, budget/capex, budget/plan, procure/proposals, procure/renovations, contracts, contracts/payments, docbundles, import): hscroll 0, rowsOff 0, clipped 0.
- [ ] `.claude/skills/impeccable/scripts/impeccable detect` (CDP nếu có) trên các trang đó: không còn nested-card / skipped-heading / line-length / straggler thật; báo nhầm ghi lý do.
- [ ] Ảnh trước / sau 1440 + 390 ở `$S/p4b/`. Tắt demo.

## Ghi chú / bẫy đã biết
- S = `/tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad`; demo `.claude/skills/web-layout/scripts/run_demo.sh <cổng>` (vd 8844) + `backend/scripts/seed_spend.py --url`; mật khẩu đọc từ `$S/demo_pass` trong script, không in.
- `spViews` / `spToolbar` (P-3b) và `spHead` (P-3c, `done`) trong `spend.js` — dùng, đừng đổi hành vi.
- Hook Impeccable: lỗi thật thì sửa. Không `navigateTo(` / `history.*` trong view.
