# Mục tiêu
Nối Ngân sách (Opex / Capex) với Hợp đồng & thanh toán trên giao diện: mỗi khoản ngân sách thấy hợp đồng + đã ký / đã trả so với ngân sách; tổng quan có kế hoạch vs thực hiện; danh sách hợp đồng thấy thuộc ngân sách nào.
# Ngoài phạm vi
Không đổi schema. Không thêm số mới vào PDF / Excel tổng quan (lần sau). Không đổi menu.
# Ràng buộc & quyết định
- D1 Giá trị hợp đồng = Σ amount các đợt thanh toán (Contract không có trường giá trị). Hợp đồng chưa có đợt = 0.
- D2 "Đã ký" (contracted) = Σ amount đợt của hợp đồng status `signed`. "Đã trả" (paid) = Σ COALESCE(paid_amount, amount) của đợt status `paid` (mọi hợp đồng của khoản).
- D3 Ngân sách: Opex = amount_gross; Capex = Σ amount_gross hạng mục của dự án.
- D4 Mức: paid > budget → `bad` (CẢNH BÁO); contracted > budget → `warn` (THEO DÕI); còn lại `ok`; chưa có hợp đồng → `na`.
- D5 Một helper `spend/execution.py`, truy vấn gom theo lô (không N+1), dùng cho Opex detail, Capex detail, danh sách hợp đồng, tổng quan ngân sách.
- D6 Tổng quan: thực hiện tính theo khoản Opex / dự án Capex có mặt trong các dòng đã lọc, gán vào năm tài chính của khoản; Capex tính cả dự án (hợp đồng ở mức dự án) — ghi chú trên giao diện.
# Tiêu chí hoàn thành
- [ ] tests/test_spend_execution.py (số liệu cụ thể: level, by_line, report totals/years) pass
- [ ] pytest -m "not slow" pass; pyflakes sạch
- [ ] Demo: Opex/Capex detail có khối Hợp đồng & thanh toán + nút Tạo hợp đồng; danh sách hợp đồng hiện mã ngân sách + đã trả/ngân sách; tổng quan có thẻ Đã ký HĐ / Đã thanh toán
# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| SL-1 | Backend execution.py + gắn vào 4 API + test | — | TB (tiền) | todo |
| SL-2 | Frontend 4 màn hình + docs | SL-1 | TB | todo |
