# Challenges: ISO-5
## Gate 1 plan (26/12/2026), PASS WITH CONCERNS
- C-01 [Major] `verified_on` cũ làm báo cáo kỳ sai: Accepted. Tự kiểm tra ghi ở cột riêng `self_checked_on`, `verified_on` chỉ là ngày người khác kiểm tra; không đạt thì xoá ngày tự kiểm tra.
- C-02 [Major] Cờ rời nhãn, nơi quên cờ in "Đã đóng": Accepted theo phương án khác của Fable. Cột `status` giữ `done`, `actions.state()` trả `self`; nhãn tính một chỗ ở `_out`. Pod cũ in "Chờ kiểm tra".
- C-03 [Major] Danh sách thứ ba trùng Inbox: Accepted. Bỏ `GET /api/iso/work`; trang ghép ba API sẵn có của ba tab. Sự cố thiếu bài học và thiết bị thiếu biên bản xoá chỉ hiện ở bảng biện pháp còn thiếu.
- C-04 [Major] Lộ chéo quyền: Accepted. Ba API `iso` tự lọc quyền; `evidence.overview` chỉ gọi khi có `audit`; KP ghép ở trình duyệt.
- C-05 [Minor] Lối vào cũ: Accepted, thẻ báo cáo và điều khoản 9.3 trỏ sang Biện pháp. Vai chỉ có `audit` mở mục ISO vào thẳng Biện pháp.
- C-06 [Minor] Chuỗi `fix` tĩnh: Accepted, bỏ; dùng câu còn thiếu + nút mở trang sẵn có.
- C-07 [Minor] `server_default`: Accepted cho `iso_action_log.self_check`.
- A1 cùng người khác tài khoản: so thêm email; phần còn lại ghi trong hướng dẫn. A2 (khôi phục sang máy khác rồi đổi username) và A3 (phụ trách khác người ghi): chấp nhận.
## Gate 2 code (26/12/2026), PASS WITH CONCERNS; rà bảo mật không có mức cao / vừa
- C-08 [Minor] Pod cũ mở lại mà không xoá ngày tự kiểm tra: Accepted, `done()` xoá.
- C-09 [Minor] Việc cần làm ghi đè kỳ / số liệu của trang Biện pháp: Accepted, dùng biến cục bộ.
- C-10 [Minor] Một người không mở lại được điểm tự đóng: Accepted, tự mở lại được, không tự xác nhận lần hai.
- C-11 [Minor] Chữ "chưa làm", tiêu đề, mức khi hạn còn xa: Accepted.
- C-12 [Minor] Điểm tự đóng mất dấu ở kỳ sau: Accepted, số tồn mọi kỳ ở Việc cần quyết định. Một điểm có thể tính ở hai kỳ (kỳ tự kiểm tra, kỳ người khác kiểm tra): chấp nhận, hai số tách riêng.
- Rà gọn: hoãn việc trang tải cả nhật ký bước (bảng nhỏ).
