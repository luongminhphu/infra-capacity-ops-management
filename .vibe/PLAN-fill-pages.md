# Mục tiêu
Mọi báo cáo PDF lấp đầy trang ≥ 85 % (người dùng 30/11): mọi trang trừ trang cuối của phụ lục / danh sách; báo cáo 1 trang cũng phải đầy.

# Hiện trạng (đo 30/11, `scratchpad/fillaudit/results.json`, `sheet.png`)
- 13 báo cáo nhiều trang có 19 trang < 0,85 (5 báo cáo đang được viết lại: Capacity ×3, Backup, Sizing). Nguyên nhân chung: `report_pdf.py:971` `.section { break-inside: avoid }` đẩy cả mục sang trang sau; ngắt trang cứng trước phụ lục (`report_pdf.py:920`, `:2298`, `report_annual.py:109`).
- 6 báo cáo 1 trang thấp: Báo giá hãng 0,54 · DR 0,63 · Endpoint 0,67 · Showback 0,71 · Ngân sách 0,74 · Cải tạo 0,76.

# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| F-01 | Helper đo độ lấp dùng chung trong test (`backend/tests/pdf_fill.py` từ `scratchpad/fillaudit/fill.py`) + test quét mọi PDF demo (đánh dấu xfail báo cáo chưa sửa, danh sách giảm dần) | Capacity R-09 xong | Thấp | todo |
| F-02 | Sửa tầng chung: `.section` cho phép ngắt (giữ tiêu đề + vài dòng đầu: `break-after: avoid` cho tiêu đề, bảng ngắt theo dòng, khối nhỏ `break-inside: avoid`), bỏ ngắt trang cứng trước phụ lục → đo lại toàn bộ | F-01 | TB (mọi PDF) | todo |
| F-03 | Báo cáo nhiều trang còn thiếu sau F-02 (xcheck, VM theo hệ thống, tổng hợp tài sản, tổng kết năm, rà soát owner, OME, tóm tắt license) | F-02 | Thấp | todo |
| F-04 | 6 báo cáo 1 trang: phóng hình / thêm hình đã có dữ liệu | F-02 | Thấp | todo |
Backup / Sizing / Capacity: luật áp trong plan riêng của từng báo cáo.
- F-04 deferred: report_renovation.py dùng .replace('<td>', …) thêm padding — chuyển thành tham số data_table khi chạy /simplify (quy tắc 12).
