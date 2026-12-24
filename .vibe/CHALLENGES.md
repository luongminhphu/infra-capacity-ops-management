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
