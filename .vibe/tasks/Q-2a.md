# Q-2a: Tổng quan ngân sách gọn ở 390, đọc itemScope, biểu đồ đổi theo theme
## Mục tiêu
Trang Tổng quan ngân sách (Tài chính → Báo cáo chi phí, `frontend/js/views/spend_report.js`) ở 390 px ngắn hơn ≥ 30 % so với 6.772 px (demo seed), không còn khối toàn số 0, tiêu đề tách ý; web dùng cờ `execution.itemScope` của server; biểu đồ đổi màu ngay khi đổi theme; bảng "Xem bảng" của biểu đồ không tràn ở 390.
## Bối cảnh cần biết
- PLAN.md D7 (uiChart nhận hàm config + vẽ lại khi có sự kiện `ico-theme`, `theme-init.js:15`; vòng này chỉ Tổng quan truyền hàm, view khác giữ nguyên), D1.
- Q-1b: server trả `r.execution.itemScope` (bool). Web hiện tự suy `narrowed` ở `spend_report.js:206` → đọc cờ, fallback tự suy khi thiếu cờ (pod cũ).
- Critique vòng 2 (`.impeccable/critique/2026-12-07T20-59-12Z__frontend-js-views-spend-js.md`, gitignored, đọc được): Tổng quan 390 dài 6.772 px vì nhóm lặp "Dòng 1 · Capex 0 đ"; "Theo bước" 10 dòng số 0; tiêu đề ghép lời khuyên FY năm sau với tổng FY năm nay (3 dòng ở 1440); cột Tổng của bảng hết hạn theo tháng bị cắt trong vùng cuộn ở 390. Gợi ý dòng: `spend_report.js:84`, `:352`, `:357`.
- `ui.js`: `uiChart` ~763-785, "Xem bảng" ~1348-1380.
- Quy tắc CLAUDE.md 3 (không đụng `core.js`), 6 + MASTER §8 (biểu đồ), 9, 12, 13; skill `web-layout`, `dataviz` (đã có palette của dự án — dùng `chartPalette`). Hook Impeccable bật.
## Phạm vi
- Được sửa: `frontend/js/views/spend_report.js`, `frontend/js/ui.js` (chỉ `uiChart` + plugin "Xem bảng"), `frontend/css/modules.css` (cuối file).
- KHÔNG sửa: `spend.js`, `payments.js`, `spend_docs.js`, `spend_contract.js`, `spend_capex.js` (task Q-2b đang sửa), backend.
## Yêu cầu chi tiết
1. Ẩn cột Capex (và dòng nhóm) khi toàn bộ Capex trong khối = 0 ở bảng Nhà cung cấp và Theo loại; "Theo bước": gộp các bước số 0 thành một dòng "N bước không có khoản" (hoặc ẩn, nêu một câu). Không bỏ thông tin khác 0.
2. Tiêu đề / kết luận: tách "tổng FY đang xem" và "lời khuyên năm sau" thành hai dòng / khối riêng.
3. `itemScope`: dùng `r.execution.itemScope` nếu có (`=== false` → như `narrowed`), fallback biểu thức cũ.
4. `uiChart(el, config | () => config)`: nếu là hàm, gọi để dựng; nghe `document` `ico-theme` → dựng lại (destroy cũ), gỡ listener khi `destroy()`. Tổng quan truyền hàm (palette đọc trong hàm). View khác không đổi.
5. "Xem bảng" ở 390: bảng dữ liệu biểu đồ không làm tràn trang (cuộn trong khung hoặc xếp chồng), cột cuối (Tổng) không bị che bởi khung cuộn — kiểm cả bảng hết hạn theo tháng của heatmap.
6. Đo chiều cao trang ở 390 trước / sau trên demo seed (ghi số), xác nhận seed rơi vào nhánh Capex = 0 (nếu không, ghi rõ khối nào được rút).
## Tiêu chí hoàn thành (phải chạy được)
- [ ] `node --check` 2 file JS; `cd backend && python -m pytest -q -k "frontend or report_center or api_usage or spend_report or overview"` pass
- [ ] Playwright (demo cổng riêng, seed như `$S/seed8850.js` — xem dưới): đổi theme qua `icoTheme.set('dark')` → màu canvas biểu đồ đổi (so pixel / config) không reload; chiều cao trang 390 giảm ≥ 30 %; `ui_audit.js` trang Báo cáo chi phí 1440 + 390 sạch
## Ghi chú
- Seed demo: script `/tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad/seed8850.js` (sửa cổng trong bản sao của bạn). Mật khẩu đọc từ file `scratchpad/demo_pass` trong script, không in. Demo: `.claude/skills/web-layout/scripts/run_demo.sh <cổng>`, tắt khi xong. Probe chặn request ghi trừ login và `POST /api/spend/reports/budget` (đọc).
- Coder khác sửa song song file ngoài phạm vi; không git stash / checkout. Không commit. Không in biến môi trường / bí mật.
