## Gate 1 backlog (05/12/2026) — PASS WITH CONCERNS
- F1/F2/F3 Major mục 5 (license hết hạn trong assess): snapshot recompute, trạng thái "chưa khai" + mất đơn giá, `validTo` có thể là hạn SA của perpetual → **Rejected cho PR này, chuyển "Cần chủ sản phẩm quyết"**: cần đếm production `owned AND valid_to < now()` theo product (Q1) và chốt nghĩa ô "Hết hạn" trước khi đổi số tuân thủ.
- F4 Major `_like` owners khác `like_pattern` → Accepted: mcp_server thay thẳng; owners giữ vỏ `like_pattern(str(q).strip().lower()[:80])`, `escape="\\"` ở mọi `.like()`, giữ `*`→`%` sau escape; test SQLite app_db / web* / 50%.
- F5 Major retry filetext → Accepted: UPDATE dòng cũ + luôn đóng dấu `extracted_at`; file mới chạy trước; thử lại error ≤ 3 dòng / vòng bằng ngân sách dư, `ORDER BY extracted_at`; BlobError giữ `break`; test 8 ngày / 6 ngày / ok / empty.
- F6 Major seed rule sets → Accepted phương án nhỏ: cờ module "đã seed trong tiến trình" (giữ lời gọi lúc đọc). Không thêm UNIQUE (Q2 cần kiểm production).
- F7 Minor `?ci=` → Accepted (gửi BL-3): AND với phạm vi owner, tắt snapshot, int.
- F8 Minor serial bundle → Accepted: khử trùng theo khoá `norm_serial(x) or x`, giữ chữ hiển thị, trước kiểm `max_serials`; gộp `_serial_list` nếu gọn; dữ liệu cũ không chuẩn hoá lại.
- F9 Minor → Accepted: grep test / frontend chuỗi cũ.

## Gate 2 backlog (05/12/2026) — PASS WITH CONCERNS
- F1 Major `?q=` đè ô tìm mỗi lần render → Accepted: nhận một lần mỗi hash (mẫu `infra.js::infraTakeQuery`).
- F2 Major Xu hướng chưa đọc `?q=` → Rejected: trang Xu hướng không có ô tìm; ghi PR.
- F3 Minor `_SEEDED` theo URL → Accepted: `WeakSet` theo engine (`db.get_bind()`); bỏ câu "seed bị xoá quay lại khi restart" (Q1).
- F4 Minor UPDATE retry → Accepted: WHERE status = error, đếm theo rowcount.
- F5 Minor serial không phải chuỗi → Accepted: bỏ None, 400 cho phần tử không phải str / int.
- F6 Minor `?ci=` → Accepted phần: chỉ nhận chữ số; link từ thẻ đối tượng → Deferred (ghi PR).
