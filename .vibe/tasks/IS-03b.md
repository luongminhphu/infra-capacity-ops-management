# IS-03b: Sửa Gate 2 của ô ngày, bảng sort, màu accent
## Mục tiêu
Làm đúng C-17 … C-23 + A2 trong `.vibe/CHALLENGES-infraops-style.md` (đọc kỹ, có file:line).
## Phạm vi
Được sửa: frontend/js/ui.js, frontend/css/tokens.css (chỉ --accent), components.css / modules.css / marks.css (th-sort), các view ở C-18 (chỉ thêm `if (!uiDatesValid(<form/dialog>)) return;` đầu handler lưu), frontend/js/views/dr.js, backup.js:746, design-system/ico/MASTER.md §8 (ghi chú A2), .vibe/ref/contrast.py (thêm cặp accent).
KHÔNG dùng git stash / reset / checkout. Không commit.
## Tiêu chí hoàn thành
- [ ] tsc 0 lỗi; `cd backend && python -m pytest tests -q -m "not slow"` pass.
- [ ] `python3 .vibe/ref/contrast.py` FAIL 0 (có cặp accent trên surface / surface-2 cả hai theme).
- [ ] Playwright (demo 8797): Thiết bị DC → Quyết định → đổi sang Thanh lý → gõ được ngày; Đợt thanh toán (hoặc form spend có ô ngày khác nếu demo không có dữ liệu) gõ "5/12/26" + Lưu → không có request ghi; Esc trong lịch đóng lịch, focus về nút lịch, dialog còn mở.
- [ ] ui_audit 1440,390 × sáng / tối TỔNG 0.
