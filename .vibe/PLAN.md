# NCC — Form nhà cung cấp đóng sau khi lưu (22/12/2026)

**Mục tiêu** Lưu xong thì form đóng và hiện hồ sơ vừa lưu; lưu lỗi / trùng tên thì form mở kèm thông báo; thông báo của hộp thoại không rơi vào khung chi tiết phía sau.
**Ngoài phạm vi** hộp thoại *Nhóm chi phí chuẩn* và *Nhập lịch sử từ file so sánh* (giữ mở có chủ ý), backend.
**Quyết định** D1 dòng thông báo của khung chi tiết là `#spPaneMsg`, `#spDialogMsg` chỉ còn ở hộp thoại dùng chung.
**Tiêu chí** DEMO 1440 + 390 px: thêm, sửa, trùng tên, lỗi mạng, email sai; `pytest tests -q`.
