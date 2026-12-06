# SD-2: Excel vẽ so sánh + route + mail drafts + docs
## Mục tiêu
`excel_systems.build_xlsx` vẽ dữ liệu so sánh từ SD-1; route `/api/systems/report.xlsx` và file đính kèm bản nháp email rà soát dùng so sánh.
## Bối cảnh
- `.vibe/PLAN-system-diff.md` (D4, D5, D7, D8), `.vibe/CHALLENGES-system-diff.md`. SD-1 đã xong: đọc `owners/inventory.py` để biết khoá (`baseline`, `baselineMissing`, `added`, `removed`, `vm["diff"]`, tổng).
- Quy tắc: 6 (Excel HSC qua `excel_style`, không hard-code màu mới — dùng màu/fill có sẵn trong `excel_style.py`), 9 (cột IP), 12 (dùng `_write_rows`, tô lại sau khi ghi, không viết bản riêng). Skill `hsc-design-system`.
## Phạm vi
- Được sửa: `backend/app/excel_systems.py`, `backend/app/routers/owners.py` (route report.xlsx), `backend/app/owners/mail_drafts.py` (chỗ gọi inventory.build cho file đính kèm), test `backend/tests/test_system_diff.py` (thêm test Excel), `docs/huong-dan-chi-tiet.md` (mục báo cáo VM theo hệ thống).
- KHÔNG sửa: inventory.py (trừ bug rõ ràng — báo lại), PDF, frontend, exports.py.
## Yêu cầu
1. Không có `baseline` (không so hoặc chưa có kỳ) → file như cũ; nếu compare bật mà không có kỳ: một dòng ghi chú "Chưa có kỳ rà soát trước để so" ở sheet Tổng hợp.
2. Sheet "VM theo hệ thống": thêm cột cuối "So với <nhãn kỳ>": "Mới" / "Mới — chuyển đến" / "Đã bỏ — đã xoá" / "Đã bỏ — chuyển hệ thống khác" / "Đã bỏ — chưa gán" / trống. Dòng Mới: fill nhấn nhạt (màu có sẵn của excel_style) + chữ đậm. Dòng Đã bỏ: font strike=True, màu xám có sẵn; đặt cuối nhóm của hệ thống; ô số lấy từ removed, IP trống ghi "—". Chú giải một dòng phía trên bảng hoặc dưới tiêu đề.
3. Sheet "Tổng hợp": thêm cột "+ Mới" / "− Đã bỏ"; hệ thống `baselineMissing` ghi "Không có trong kỳ <nhãn>" ở cột ghi chú (hoặc ở "+ Mới"). Dòng tiêu đề / ghi chú nêu mốc so.
4. Route: `compare` query: không truyền → True; "0" → None; chuỗi khác → nhãn kỳ (giới hạn độ dài 16, chỉ `[0-9A-Za-z/-]`, sai → 400 hoặc coi như tự động — chọn 400 với thông báo tiếng Việt).
5. mail_drafts: file đính kèm gọi `inventory.build(..., compare=True)`. Placeholder `{vm_count}` và PDF không đổi (đếm từ `vms`).
6. Docs: mô tả ngắn cột so sánh, cách chọn mốc (kỳ trước kỳ hiện tại, `?compare=`), nhãn lý do.
## Tiêu chí hoàn thành
- [ ] Test Excel: openpyxl đọc file: ô dòng Đã bỏ `font.strike` True; dòng Mới có fill khác mặc định; tiêu đề cột so có nhãn kỳ; sheet Tổng hợp có số +/−.
- [ ] Test route: `?compare=0` không có cột so; `?compare=bad!` → 400.
- [ ] `python -m pyflakes` các file sửa sạch; `cd backend && python -m pytest tests -q -k "owner or system or review or mail or report_center"` pass.
