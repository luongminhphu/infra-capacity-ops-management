# LOG
Nhật ký trước 07/12/2026 đã gom vào `HISTORY.md` (bản đầy đủ: `git show b79dfa9:.vibe/LOG.md`).

## 2026-12-07 — Tài chính PR1 đóng (#300), mở PR2
- F-04 xong (gắn hàng loạt, Đợt đang chờ, tờ trình → hợp đồng). Thư viện API chuyển vào tab Cài đặt (test menu).
- /simplify 4 hướng → F-05a (backend) + F-05b (frontend). Không làm: khối Liên quan hợp đồng giữ renderer riêng (shape khác `spRefsHtml`); guard `typeof` ngoài phạm vi.
- /security-review: không lỗi chặn; sửa phạm vi gắn hàng loạt (chỉ hồ sơ liên kết). Editor ghi giá trị khi tạo hợp đồng / lập lịch → chủ sản phẩm giữ (D18).
- Full pytest 2027 passed; ui_audit tài chính sáng + tối 1440 / 390 sạch.
- PR2: critique lần 2 25/40 → Gate 1 C-23…C-28; F-11a, F-11b, F-11c (+ Gate 2), F-12, F-13 xong. Đích critique 36/40, vươn 40/40 (`GAP.md`).
- Dọn `.vibe/`: gom PLAN / CHALLENGES / archive / brief cũ vào `HISTORY.md`, gộp GAP-36 + GAP-40 thành `GAP.md`.
