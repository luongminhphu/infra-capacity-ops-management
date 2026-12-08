# Q-6b: Tab trạng thái Capex
## Mục tiêu
Danh sách Capex có hàng tab trạng thái (cùng kiểu `spViews` như Hợp đồng / Đợt thanh toán), thay cho việc phải mở popover "Lọc" để chọn trạng thái. Critique H7: lọc nhanh theo trạng thái bằng một bấm.
## Bối cảnh cần biết
- `frontend/js/views/spend_capex.js`: `CPX_DEFAULT` (dòng 8, có `status`), `CPX_STATUS`, popover Lọc (~64-67) đang có select Trạng thái; mẫu `spViews(attr, current, [[key, label]...])` + `spToolbar(...)` dùng ở `payments.js` (`PAY_VIEWS`) và `spend_contract.js`. Bộ lọc lưu qua `spFilterSave` / hash (giữ nguyên cơ chế).
- Backend `list_projects` đã lọc `status` — không cần sửa backend.
- Quy tắc CLAUDE.md 5, 6 (MASTER §6; skill `web-layout`: chạy `ui_audit.js` 1440 + 390), 12, 13. Hook Impeccable chạy sau khi sửa file giao diện.
## Phạm vi
- Được sửa: `frontend/js/views/spend_capex.js`, `frontend/css/modules.css` (cuối file nếu cần).
- KHÔNG sửa: `spend.js`, `ui.js`, file khác.
## Yêu cầu chi tiết
1. Tabs: "Đang làm" (mặc định: nháp + chờ duyệt + đã duyệt + đang triển khai — đọc `CPX_STATUS` / `capex.PROJECT_STATUSES` để chọn đúng tập; nếu backend chỉ lọc một trạng thái thì "Đang làm" = không gửi status và lọc phía client các trạng thái chưa đóng / huỷ, ghi rõ), từng trạng thái chính, "Tất cả". Chọn số tab ≤ 5 cho vừa 390 px (gộp hợp lý; ghi lý do trong báo cáo).
2. Bỏ select Trạng thái khỏi popover Lọc (tab thay thế); chip lọc / "Xoá lọc" / hash giữ đúng.
3. Đếm trạng thái trong tab nếu dữ liệu đã có trong danh sách tải về (không gọi thêm API).
## Tiêu chí hoàn thành (phải chạy được)
- [ ] `node --check frontend/js/views/spend_capex.js`; `cd backend && python -m pytest -q -k "frontend or spend_capex or api_usage"` pass
- [ ] Playwright demo (cổng riêng, tắt khi xong): bấm từng tab → danh sách lọc đúng, reload giữ tab; `ui_audit.js` `budget/capex` 1440 + 390 sạch
## Ghi chú
- Coder khác đang sửa song song file ngoài phạm vi. Không commit. Không in biến môi trường hay bí mật; mật khẩu demo đọc trong script.
