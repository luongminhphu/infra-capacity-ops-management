# CHALLENGES — UI9 (Gate 1: PASS WITH CONCERNS, 0 Blocker / 6 Major / 2 Minor)
- C-01 [Major] Bắt `invalid` toàn cục đệ quy: Accepted → bỏ, thêm `novalidate` + `uiFormValid` ở form còn thiếu.
- C-02 [Major] `/None`: Accepted → None = "không gửi" ở mọi khoá option của nguồn (một helper); giá trị `/None` đã lưu đọc như trống.
- C-03 [Major] Hai phép đo Sophos khác nhau: Accepted → D7 đổi: giữ hai số, đặt tên rõ ("Có agent" / "Đạt"), không đổi PDF, Excel, ISO, Inbox.
- C-04 [Major] Hoàn tác xoá cửa sổ bảo trì: Accepted → chỉ cho cửa sổ lẻ, chưa bắt đầu, không gắn kế hoạch nâng cấp; còn lại xác nhận. Route sửa dùng `require_owner_admin`.
- C-05 [Major] Focus lên nút phá huỷ của dòng khác: Accepted → chỉ khớp theo id / khoá đối tượng, không khớp thì focus vùng chứa; chạy khi focus còn ở `<body>`, không hộp thoại mở, `preventScroll`.
- C-06 [Major] Ô tiền: Accepted → chỉ nhận khi đúng một cách hiểu, bắn `input`, có bảng test.
- C-07 [Minor] D9: Accepted → kiểm hết rồi mới ghi; thứ tự kiểm trên giá trị đã gộp; giá trị cũ ngoài khoảng giữ nguyên khi đọc.
- C-08 [Minor] Duyệt phiếu: Accepted → bắt buộc theo loại phiếu, "Sửa lại duyệt" dùng `POST /review` có sẵn.
- Q1 uỷ quyền merge: tin nhắn của chủ sản phẩm 24/12 23:15 giờ VN. Q2 giữ nguyên giá trị cũ.

## Gate 2 UI9-0 (PASS WITH CONCERNS, 2 Major / 3 Minor), đều Accepted, đã sửa
- C-09 [Major] Gõ tay "1.200.000,00" thành 120 triệu → nhóm cuối sau dấu phải đủ 3 chữ số, không thì ô báo lỗi và form không lưu; "-5" báo không hợp lệ.
- C-10 [Major] Điện thoại: focus rơi ra sau khung chi tiết đang mở → về nút quay lại trong khung; vùng dự phòng không vẽ vòng focus.
- C-11 [Minor] Dán "1.200.000 VNĐ" → đọc được. C-12 [Minor] Nút trùng selector ở nhiều dòng → chỉ giữ focus theo selector duy nhất. C-13 [Minor] Hành vi trình duyệt chỉ thử tay bằng Playwright (repo không có test trình duyệt).
## Gate 2 UI9-8 (PASS WITH CONCERNS, 0 Blocker / 2 Major / 3 Minor)
- C-32 [Major] Ghi nhiều đợt thanh toán lỗi giữa chừng mất Hoàn tác, tích lại đợt đã ghi: Accepted → đóng hộp thoại, thông báo nêu đợt lỗi, Hoàn tác cho đợt đã ghi.
- C-33 [Major] Hoàn tác bỏ dòng kế hoạch từ form không trả ghi chú cũ: Accepted.
- C-34 [Minor] Bỏ dòng không hỏi lý do: Rejected, chủ sản phẩm đã chọn vậy ở #366.
- C-35 [Minor] Câu kết luận Tổng quan nêu hạn của mọi năm khi năm lọc trống: Accepted. C-36 [Minor] Thêm test: Accepted một phần (ghi nhiều đợt).
