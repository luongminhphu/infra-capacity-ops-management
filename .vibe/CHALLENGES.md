# CHALLENGES: UI10
## Gate 1 (PASS WITH CONCERNS, 2 Blocker / 3 Major / 1 Minor)
- C-01 [Blocker] `level=na` cho tủ làm vỡ Excel / web, che cảnh báo U: Accepted, giữ `level`, nhãn theo `powerStatus`.
- C-02 [Blocker] Đổi kết quả `assess` làm đổi `result_hash` của bản chụp: Accepted, chỉ sửa lớp hiển thị.
- C-03 [Major] `spend/report.py` dùng trạng thái thô: Accepted, một hàm nhãn chung; bộ lọc giữ nguyên.
- C-04 [Major] File hai brief cùng sửa: Accepted, chia theo chủ file; `modules.css` có 9 khối đặt sẵn.
- C-05 [Major] Việc đổi nghiệp vụ (kênh gửi, diễn tập, hoàn tác duyệt): Accepted, đưa ra ngoài phạm vi.
- C-06 [Minor] Gom dòng Inbox làm đổi `alertKey`: Accepted, gom ở `home.js`.
## Gate 2a, phần nền + 1, 2, 3, 4, 7 (PASS WITH CONCERNS, 0 Blocker / 3 Major / 9 Minor)
- C-07 [Major] Agent có cảnh báo đã chặn vẫn ghi "mã độc chưa xử lý": Accepted → `threat_reason` theo loại Sophos ghi + đã chặn hay chưa; lý do có ở PDF; test.
- C-08 [Major] "Làm trước" nhận ra mã độc bằng chữ chỉ có ở demo: Accepted → trường `threat` trên mục Inbox (không vào khoá).
- C-09 [Major] Đọc hết thành viên hệ thống: Accepted cho snapshot (`owners.service.attach_system`, chỉ đọc VM của bảng) và diễn tập (chỉ hệ thống đó). Gợi ý theo thư mục (`_suggest`): Rejected, một truy vấn mỗi trang, cùng bậc với `coverage` đang đọc mọi VM chưa gán.
- C-10 [Minor] VM diễn tập phải thuộc hệ thống: giữ (brief yêu cầu, ô VM không bắt buộc), so khớp không phân biệt hoa thường.
- C-11 [Minor] Duyệt nhiều đề xuất owner chạy lại bộ gán mỗi lần: Deferred, đã thêm tiến độ; làm khi có hàng trăm đề xuất.
- C-12 [Minor] Giao > 200 sự cố, nhãn "Nguy cơ mất dữ liệu", câu mức ở kiểm tra trước thay đổi, tiêu đề "Đang vượt ngưỡng", ô tìm mất chữ, radio khi bỏ thay đổi, nhãn nhóm client backup, "Hoàn tác" mất khi đóng sheet: Accepted, đã sửa.
- Q2 tắt rồi bật lại quy tắc lệch cấu hình mở sự kiện mới: chấp nhận, đúng là quy tắc đã ngừng tính trong khoảng đó.
