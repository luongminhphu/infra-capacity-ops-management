# LOG
- 22/12 QP: chủ SP báo vẫn thiếu quyền sau khi gán role → PLAN, Gate 1.
- 22/12 Gate 1 + Gate 2 PASS WITH CONCERNS. /simplify: tách 2 nhánh lỗi, `_refused` dễ đọc hơn, dùng `extras._moid`. Chưa sửa: `_resting` nhận dòng `*` bằng `status` thay vì chữ — dòng `*` cũ trên máy thật là `error`, đổi ngay thì *Quét ngay* bị chặn 24 giờ. /security-review: không có phát hiện.
- 22/12 pytest: 3.414 pass / 7 skip / 2 fail khi chạy 4 tiến trình song song (test tốc độ endpoint, test che tên MCP phụ thuộc thứ tự), chạy riêng 2 test đó pass.
