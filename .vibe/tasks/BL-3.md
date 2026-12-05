# BL-3: tồn đọng giao diện (mục 7, 8, 11, 12 của .vibe/PLAN-backlog.md)
## Phạm vi
- Được sửa: frontend/js/views/capacity.js, history.js, incidents.js, owners.js, xcheck.js, backup.js, spend_renovation.js; backend/app/routers/incidents.py + backend/app/events/changes.py (chỉ mục 8); test backend cho mục 8.
- KHÔNG sửa: ui.js (trừ khi cần thêm một kiểu ngày ngắn cho uiDateTime — nếu cần, thêm tối thiểu và nói rõ), core.js, capacity.py.
## Yêu cầu
7. Capacity (bảng host / VM) và Xu hướng (history.js) đọc `q` từ hash bằng `uiHashParams()` khi render, theo mẫu `incidents.js` ~379. Chỉ đặt ô tìm kiếm ban đầu; không đổi hành vi khi không có `q`.
8. Nhật ký thay đổi (`incidents.js::renderChangesView`, `GET /api/changes`): thêm tham số `ci` (int, CI id) lọc `change_log.ci_id` trong SQL (xem cột thật trong events/models.py); FE thêm `ci` vào danh sách khoá đọc từ hash và gửi lên API; hiện một chip / dòng "Đang lọc theo CI #id" có nút bỏ lọc nếu mẫu sẵn có cho phép, không thì một dòng ghi chú. Test: 2 thay đổi khác CI, `?ci=` chỉ trả một.
11. Thay các hàm định dạng ngày riêng bằng `uiDateTime(v, style)` (ui.js ~370): `history.js:60 fmtShortDate`, `xcheck.js:12 xcDate` (bỏ lớp bọc, gọi thẳng), `owners.js:441 ddmm`, `incidents.js:188 day`, `backup.js:140 toLocaleTimeString`. Kết quả hiển thị phải giữ nguyên dạng (dd/mm hay dd/mm/yyyy, giờ:phút); nếu uiDateTime không có kiểu tương ứng thì giữ hàm cũ và ghi lại, đừng đổi dạng hiển thị.
12. Tài liệu dự án (spend_renovation.js ~340 `#docVendor`): thêm `<datalist>` gợi ý tên nhà cung cấp từ API danh sách NCC sẵn có (grep `/spend/vendors` trong frontend/js để tìm cách các trang khác lấy); vẫn cho gõ tự do. Tải danh sách một lần khi mở form (không mỗi phím).
## Tiêu chí
- [ ] `cd backend && python -m pytest tests -q -k "change or incident"` pass; pyflakes file py đã sửa.
- [ ] `npx -y -p typescript@5.6.3 tsc -p frontend/jsconfig.json` sạch.
- [ ] Demo (`ICO_PASS=Demo-Pass-12345 bash .claude/skills/web-layout/scripts/run_demo.sh 8765`): Playwright mở `#/capacity?...q=` (xem routes.js đường dẫn thật), `#/ops/changes?ci=<id>` (đường dẫn thật trong routes.js), form tài liệu dự án có gợi ý NCC; `ui_audit.js --widths 1440,390` cho các trang sửa sạch. Tắt demo khi xong.
- Không commit.
