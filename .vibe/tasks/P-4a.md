# P-4a: Không lặp trạng thái; 1 pill mỗi dòng Opex; KPI Capex / Kế hoạch qua `uiKpiStrip`; nhãn hết hạn rõ (H8)

## Mục tiêu
Critique H8 (Tối giản) = 3 → 4 ở phần nội dung: "Trạng thái lặp 3 lần; 2 pill cùng mức mỗi dòng". Một màn hình nói mỗi trạng thái một lần; KPI mọi danh sách Tài chính cùng một component.

## Bối cảnh cần biết
- PLAN.md D1, D2, D4. Critique `.impeccable/critique/2026-12-07T16-50-42Z__frontend-js-views-spend-js.md` (H8, persona Casey "KPI đẩy danh sách xuống").
- P-3a / P-3c đã làm đầu khung (`spHead` / `spWfHead` trong `spend.js`): dòng đầu khung đã nói trạng thái / bước kế — đây là chỗ GIỮ; các chỗ khác trong cùng khung lặp lại cùng ý thì bỏ.
- Quy tắc CLAUDE.md 6 (4 mức trạng thái glyph + nhãn qua `uiPill`; nhãn trung tính `uiTag`), 12, 13. Skill `web-layout`, `spend-module`.

## Phạm vi
- Được sửa: `frontend/js/views/spend.js`, `spend_capex.js`, `spend_contract.js`, `payments.js`, `spend_payment.js`, `spend_plan.js`, `frontend/css/modules.css` (cuối file).
- KHÔNG sửa: `spend_quote.js`, `spend_report.js`, backend, `ui.js` (trừ khi `uiKpiStrip` thiếu một tham số nhỏ — ghi lý do).

## Yêu cầu chi tiết
1. Khung chi tiết Hợp đồng và Đợt thanh toán: liệt kê mọi chỗ trạng thái hiện (pill đầu khung, dòng meta, stepper, sr-only, dòng "Bước tiếp"…). Giữ tối đa: 1 pill / nhãn trạng thái + stepper (nếu có) + dòng "Bước tiếp". Bỏ phần lặp. `sr-only` cho trình đọc màn hình giữ nếu không có chữ thấy được tương đương trong cùng dòng.
2. Dòng danh sách Opex: hiện có 2 pill cùng mức (vd trạng thái + hết hạn). Gộp thành 1 pill mức cao nhất (`shared` worst — dùng `LEVEL_RANK`-tương đương ở JS nếu đã có, không viết bảng mới), chữ còn lại thành `uiTag` / chữ thường.
3. Capex và Kế hoạch năm sau: dải KPI đang dựng tay → dùng `uiKpiStrip` như Opex / HĐ / Đợt (`spend.js:349`), cùng `kpi-strip-wrap`. Ở 390 px KPI không được đẩy danh sách xuống quá một màn hình (nếu helper đã có chế độ gọn / cuộn ngang trong `kpi-strip-wrap` thì dùng).
4. Nhãn hết hạn: "Hết hạn trong 12 tháng" (cửa sổ 12 tháng) và "Sắp hết hạn ≤ N ngày" (N = ngưỡng cài đặt) — rà mọi nhãn hết hạn ở Opex (views, KPI, pill) cho cùng một cách nói; không đổi logic tính.

## Tiêu chí hoàn thành
- [ ] `node --check` JS sửa; `cd backend && python -m pytest tests -q -k "frontend or spend or report_center"` pass.
- [ ] Báo cáo bảng "trước / sau" số lần trạng thái xuất hiện trong khung HĐ, Đợt; số pill mỗi dòng Opex.
- [ ] Ảnh sau 1440 + 390 (Opex, Capex, Kế hoạch, HĐ chi tiết, Đợt chi tiết) ở `$S/p4a/`.
- [ ] `ui_audit.js` 1440 + 390 các trang Tài chính: hscroll 0, rowsOff 0, clipped 0.
- [ ] Tắt demo.

## Ghi chú / bẫy đã biết
- S = `/tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad`; demo `.claude/skills/web-layout/scripts/run_demo.sh <cổng>` (vd 8843) + `backend/scripts/seed_spend.py --url`; mật khẩu đọc từ `$S/demo_pass` trong script, không in.
- P-3b vừa thêm `spViews` / `spToolbar` trong `spend.js` — dùng, đừng đổi.
- Hook Impeccable: lỗi thật thì sửa. Không `navigateTo(` / `history.*` trong view.
