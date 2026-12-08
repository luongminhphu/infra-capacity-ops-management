# Q-1b: Tổng quan ngân sách — cờ itemScope từ server, PDF / Excel có đợt vượt giá trị + mức hết hạn
## Mục tiêu
(1) `execution.for_report` / báo cáo ngân sách trả cờ cho biết số "đã trả / theo lịch" theo năm có đúng phạm vi lọc không, để web (và file xuất) không tự suy. (2) PDF + Excel Tổng quan ngân sách hiện đủ như web: dòng "Hợp đồng có lịch đợt vượt giá trị" (`scheduleOverLines`) và mức sắp hết hạn (`tone`) của các dòng sắp hết hạn.
## Bối cảnh cần biết
- PLAN.md D1 (chỉ thêm trường). Web đang tự suy ở `frontend/js/views/spend_report.js` (~206, biến `narrowed`: lọc theo loại / NCC / số tiền thì ẩn đã trả / theo lịch vì những số này đếm theo cả khoản, không theo dòng đã lọc). Task Q-2 (sau) sẽ đổi web sang đọc cờ — KHÔNG sửa JS ở task này.
- `service.expiry_tone(days_left, cfg)` là nguồn mức duy nhất; `report.py` đã dùng cho web.
- Quy tắc CLAUDE.md 6 (PDF / Excel theo HSC, skill `pdf-report` + `hsc-design-system`; trạng thái glyph + nhãn qua `pdf_kit.level_pill` / `status_pill`), 7 (escape `esc()`), 10 (số liệu như nhau mọi nơi — dùng chung dữ liệu `report` dict), 11, 12.
## Phạm vi
- Được sửa: `backend/app/spend/execution.py`, `backend/app/spend/report.py`, `backend/app/report_spend.py`, `backend/app/excel_spend.py`, test trong `backend/tests/` (vd `test_spend_overview_charts.py` hoặc file mới).
- KHÔNG sửa: frontend, `spend/service.py`, `spend/capex.py`, `spend/importer.py`, `routers/spend_import.py`, `spend/models.py`, `database.py`.
## Yêu cầu chi tiết
1. Đọc web `spend_report.js` (~200-215) để biết chính xác bộ lọc nào làm `narrowed`. Server thêm vào kết quả báo cáo trường `itemScope` (bool: true = số đã trả / theo lịch đúng phạm vi lọc; false khi có bộ lọc theo dòng như web đang suy). Test: không lọc → true; lọc vendor → false.
2. PDF (`report_spend.py`): nếu `itemScope` false thì không in số đã trả / theo lịch (hoặc in kèm ghi chú như web — chọn cách web đang làm). Thêm khối / dòng `scheduleOverLines` (mã HĐ, khoản, vượt bao nhiêu) khi có; cột / pill mức cho dòng sắp hết hạn theo `tone` (4 mức, glyph + nhãn).
3. Excel (`excel_spend.py`): tương tự — sheet / cột có `scheduleOverLines` và mức sắp hết hạn bằng chữ (AN TOÀN / THEO DÕI / CẢNH BÁO / VƯỢT NGƯỠNG theo `shared/levels.py::LEVEL_TEXT`).
4. Không gọi lại hàm tổng hợp hai lần (quy tắc 12): PDF / Excel dùng dict báo cáo đã dựng.
## Tiêu chí hoàn thành (phải chạy được)
- [ ] `cd backend && python -m pytest -q -k "spend_report or overview or report_center or pdf_fill"` pass (pdf_fill chậm ~2 phút)
- [ ] test mới: itemScope true / false; PDF + Excel có mã HĐ vượt lịch khi dữ liệu có (đọc chữ từ PDF bằng pdfplumber hoặc kiểm HTML trước khi render; Excel đọc ô bằng openpyxl)
- [ ] `python -m pyflakes` .py đã sửa
## Ghi chú
- Coder khác đang sửa song song file ngoài phạm vi. Không commit. Không in biến môi trường hay bí mật.
