# CHALLENGES (PQ)
Gate 1: 15 góp ý, đều đã xử lý
- F1 cổng Owner cho tài khoản đầy đủ: Accepted → thấy mọi hệ thống chỉ khi có nhóm Hệ thống & Owner.
- F2 dữ liệu gộp lộ nhóm bị chặn: Accepted → bảng `CARD_AREA` + `access.prune`, khối → `None`.
- F3 app role mới phải nằm trong danh sách được vào: Accepted. F4 thu role Entra: Accepted → `finance`, có audit, vai đặt trong ICO thì giữ.
- F5 nhận thiết bị kèm mã Capex: Accepted → cần Chi phí Biên tập. F6 `owner_admin` nằm trong `level()`; cửa sổ bảo trì qua `require_windows`.
- F7 route Chi phí do `require_spend` quyết. F8 tag lạ → đóng. F9 Kho báo cáo có cột `export_id`, nhóm lấy từ `exports.py` lúc đọc; bản cũ (NULL) cần đủ mọi nhóm của loại đó.
- F10 báo cáo tháng cần cả Capacity và Sự cố; email định kỳ nằm ngoài ma trận (ghi trong tài liệu).
- F11 test gọi thật, không chỉ so bảng. F12 Trang chủ "Nhận việc / Xong" theo quyền Sự cố. F13 sao lưu cấu hình gồm vai trò + ma trận.
- F14 lùi phiên bản = mọi người về quyền cũ: ghi ở PR và tài liệu. F15 ma trận đọc một lần mỗi phiên DB.
- Q3 việc chạm hệ thống thật giữ admin: Accepted.
Gate 2: PASS WITH CONCERNS, 0 Blocker
- G1 thuộc tính CI theo nhóm, G2 thẻ CI theo loại, G3 HĐH trong tìm kiếm, G4 quyết định đối soát, G7 lưu ma trận trùng lúc, G8 trạng thái nguồn, Q2 cổng Owner: Accepted, đã sửa.
- G5 snapshot license tính lại cho người không xem giá: Rejected (an toàn hơn gỡ từng ô tiền; engine đổi thì số có thể lệch với bản lưu, ghi ở `_stored_result`).
- Q1 Dọn rác thuộc nhóm Hệ thống & Owner; Q3 gói ISO là một nhóm riêng (Kiểm toán): Rejected, đúng ma trận đã duyệt.
/security-review: 1 Medium, đã sửa: báo cáo VM theo hệ thống in trạng thái backup cho người không có nhóm Backup (`show_backup`, bản lưu kho cần cả hai nhóm).
/simplify: sửa 12 điểm, trong đó Inbox lỗi 500 khi vai trò không có Hệ thống & Owner; bỏ qua lớp phủ tủ tính rồi mới ẩn (chưa đo thấy chậm).
