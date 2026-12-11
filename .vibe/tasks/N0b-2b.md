# N0b-2b: Báo cáo PDF / Excel Flex Appliance + Trung tâm báo cáo
## Mục tiêu
Xuất báo cáo Flex Appliance ra PDF và Excel, cùng số liệu với trang Backup → Flex Appliance (`flex/service.report`). Báo cáo có ở cả trang lẫn Trung tâm báo cáo (quy tắc 10).
## Bối cảnh cần biết
- Trang và service đã có (N0b-2a): `backend/app/flex/service.py::report(db, source)` là **nguồn số duy nhất**. Không tính lại số nào.
- Mẫu làm theo: N0a Chẩn đoán lỗi:
  - `backend/app/report_backup_diagnose.py` và `excel_backup_diagnose.py`;
  - route `/api/backup/diagnose/report.pdf|xlsx` trong `routers/backup.py`;
  - 2 dòng trong `exports.py`, 2 action `bk-diag-*` trong `frontend/js/views/reports.js`;
  - thẻ trong `frontend/index.html` `#viewReports`, nhóm Backup (quanh dòng 1101);
  - `tests/test_backup_diagnose_api.py`.
- Quy tắc CLAUDE.md:
  - 5 (tiếng Việt);
  - 6 (PDF / Excel theo HSC: `pdf_kit`, `report_pdf`, `excel_style`);
  - 7 (escape mọi chuỗi từ Flex bằng `esc()`; không URL do dữ liệu tạo ra);
  - 9 (VM / client kèm IP — instance có cột IP);
  - 10 (Trung tâm báo cáo);
  - 12 (helper có sẵn: `downloads.attachment()`, `pdf_kit.vn`, `data_table`, `level_pill`, `short_date`, `excel_style._sheet_title` / `_write_rows` / `_widths` / `to_bytes`);
  - 13 (`api.*`, chạy `python backend/scripts/gen_api_client.py`).
- Skill: `pdf-report`, `hsc-design-system`.
## Phạm vi
- Được sửa:
  - mới: `backend/app/report_flex.py`, `backend/app/excel_flex.py`, `backend/tests/test_flex_report.py`;
  - `backend/app/routers/flex.py` (thêm `GET /api/flex/report.pdf` và `/report.xlsx`, `?source=`, `get_current_user`, cùng `require_feature("backup")` của router, `summary=` tiếng Việt);
  - `backend/app/exports.py`;
  - `frontend/js/views/reports.js`, `frontend/index.html` (thẻ ở nhóm Backup ngay sau thẻ Chẩn đoán lỗi, nút *Mở trang* `data-nav-link="bk-appliance"`);
  - `frontend/js/views/backup_appliance.js` (2 nút PDF / Excel trên trang, qua `api.backup.<hàm>.download`);
  - `frontend/js/api_client.js` (file sinh);
  - `docs/huong-dan-chi-tiet.md` (bảng nhóm ở mục *Trung tâm báo cáo* + một câu ở mục Flex).
- KHÔNG sửa: `flex/service.py`, `flex/client.py`, `flex/collector.py`, `inbox.py`, models.
## Yêu cầu chi tiết
1. PDF (A4, một nguồn hoặc mọi nguồn nếu không truyền `source`), mỗi nguồn gồm:
   - tiêu đề nguồn + mức + giờ đọc;
   - Nhận định;
   - thẻ số dung lượng: vật lý / cấp phát / còn trống / dự trữ, % cấp phát và ngày dự báo đầy nếu có;
   - bảng Vấn đề: mức, vấn đề, node, từ khi;
   - bảng linh kiện **không ok** theo node. Không vẽ lại cả lưới; ghi "N linh kiện bình thường" cho phần còn lại;
   - nếu node có lỗi đọc phần cứng: hộp cảnh báo, ghi mã lỗi và thời điểm;
   - bảng volume theo instance, kèm ghi chú `CAPACITY_NOTE`;
   - bảng instance có IP;
   - disk pool NetBackup nếu có.
   Không có nguồn Flex → PDF vẫn tạo được, nói rõ "Chưa khai nguồn Flex Appliance".
2. Excel gồm các sheet: Tổng quan (mỗi nguồn một dòng: mức, cấp phát %, vật lý, cấp phát, còn trống), Vấn đề, Linh kiện (mọi linh kiện, có cột mức), Volume, Instance (có IP), Disk pool. Số bytes ghi dạng số (GB, 1 chữ số thập phân) để lọc được.
3. Tên file qua `downloads.attachment()` / `stamp()`. Ví dụ: `ICO_Flex_Appliance_<stamp>.pdf`.
4. `exports.py`:
   - `flex-pdf`: `archive: True`, `center: ["bk-flex-pdf"]`.
   - `flex-xlsx`: `archive: False`, `center: ["bk-flex-xlsx"]`.
   - Cả hai: `group: "backup"`, `feature: "backup"`, `role: None`.
5. `reports.js`: action `bk-flex-pdf` / `bk-flex-xlsx` gọi đúng endpoint của trang.
6. Test với số cụ thể, dùng dữ liệu demo đã đồng bộ (xem `tests/test_flex_service.py` cách nạp):
   - PDF trả 200, `application/pdf`, ≥ 1 trang; chữ trích bằng pdfplumber có "Power Supply 2" và "VƯỢT NGƯỠNG";
   - Excel có đủ các sheet, sheet Vấn đề có 2 dòng dữ liệu theo demo;
   - không có nguồn → 200;
   - tên node chứa `<script>` thì PDF không chứa thẻ đó chưa escape (kiểm HTML trung gian nếu builder trả HTML).
   - `tests/test_report_center.py`, `test_api_catalog.py`, `test_frontend_api_usage.py`, `test_owner_access.py` pass.
## Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests/test_flex_report.py tests/test_report_center.py tests/test_api_catalog.py tests/test_frontend_api_usage.py tests/test_owner_access.py tests/test_flex_service.py -q` pass.
- [ ] `python -m pyflakes` các file .py đã sửa sạch.
- [ ] Toàn bộ suite: `python -m pytest tests -q -p no:cacheprovider --deselect "tests/test_pdf_fill.py::test_pdf_fill[backup-pdf]"`. Báo dòng tổng kết nguyên văn, không pipe che lỗi.
- [ ] Lưu một PDF demo vào `.vibe/shots/flex-report.pdf` (không commit) và báo số trang.
## Ghi chú / bẫy
- Không gọi `report()` hai lần trong một request.
- Không đưa dữ liệu Flex vào `<img src>` / `url()`.
- Không chạy git stash / checkout / commit; không in biến môi trường.
