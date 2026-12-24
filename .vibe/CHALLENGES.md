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
## Gate 2 UI9-2 (PASS WITH CONCERNS, 0 Blocker / 3 Major / 3 Minor)
- C-26 [Major] vCenter đã nhớ làm "Đồng bộ ngay" chỉ đồng bộ một nguồn ở trang không hiện bộ lọc: Accepted → chỉ thu hẹp ở trang có ô chọn vCenter.
- C-27 [Major] Đổi tên nhầm class `.cp-chip` của Chi phí: Accepted → trả lại.
- C-28 [Major] Câu AN TOÀN nói "kể cả khi mất 1 host" khi chưa tính, không nêu storage: Accepted + test.
- C-29 [Minor] Kế hoạch tối ưu PDF / Excel không theo vCenter: Accepted → nhãn ghi "mọi vCenter".
- C-30 [Minor] Bộ lọc cluster từ "Thu hồi được" dính lại: Accepted. C-31 [Minor] Tuỳ chọn vCenter đã xoá nằm lại: Rejected, vô hại.
