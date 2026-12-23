# LOG — DL1
- 23/12 Khảo sát, file mẫu, chủ sản phẩm chọn bỏ ghi chú tự do. Lập PLAN, gọi Gate 1.
- 23/12 Gate 1 PASS WITH CONCERNS (F1–F7 nhận) → Opus làm T-01, T-02 (mã mẫu có sẵn). Demo: 3 bộ lọc, số dòng file = số dòng trang (14 / 5 / 1).
- 23/12 Gate 2 PASS WITH CONCERNS (F1–F6 sửa). /simplify: `_grid` nhận cột bắt đầu / cột xuống dòng, nhớ style (5.000 dòng 7 → 2 giây); chưa sửa: chữ "Thiếu ngày dùng" (Danh mục) khác "Chưa đủ dữ liệu", hai kiểu chân trang Excel. /security-review: không có phát hiện.
- 23/12 pytest 4 phần: 3.554 pass, 7 skip, 1 fail `test_pdf_fill[backup-pdf]`, chạy trên `origin/main` cũng fail y hệt.
