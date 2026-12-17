# NS4-T1: Backend nhập file AOP của FAD vào kế hoạch nháp
## Mục tiêu
Hai route preview / commit nhận file AOP (.xlsx) của FAD, ghép với dòng ICO của kế hoạch nháp, tạo / cập nhật dòng kế hoạch đúng
D-NS4-1 … D-NS4-13 trong `.vibe/PLAN.md` mục NS-4 (đọc kỹ toàn bộ mục đó trước khi code).
## Bối cảnh cần biết
- Quyết định: D-NS4-1..13 (PLAN.md). Challenge: `.vibe/CHALLENGES.md` mục NS-4 (Gate 1 v1 + v2) — đừng lặp lỗi đã nêu.
- VAT (D-NS4-4): chưa có câu trả lời chủ SP. Viết MỘT hằng `FAD_AMOUNTS = "net"` trong module mới và một hàm `_net_of(value, pct)`
  dùng ở mọi chỗ đổi số FAD → net (giá trị khác: "gross" = tách ngược `net = gross × 100 / (100 + pct)` HALF_UP, "novat" = VAT 0).
  Test chế độ "net" là chính, thêm 1 test nhỏ cho mỗi chế độ còn lại. Thuế suất dòng mới = `vat.rate_on(service.vat_calendar(db), ngày đầu năm, 10)`.
- Quy tắc CLAUDE.md: 4 (schema additive), 7 (require_spend, escape), 11 (test số cụ thể), 12 (dùng helper: `shared/xlsx_io`,
  `shared/text.norm_text` / `parse_number`, `shared/money.split`, `service._money` / `_text`, `bp.line_amounts`), 13 (route mới có `summary=` tiếng Việt).
- Skill: `spend-module`.
- DỮ LIỆU THẬT: file mẫu trong /mnt/project-files là dữ liệu tài chính thật — KHÔNG đọc, KHÔNG copy vào repo. Test dựng workbook giả
  bằng openpyxl với số giả theo cấu trúc mô tả trong PLAN ("Cấu trúc file").
## Phạm vi
- Được sửa / tạo: `backend/app/spend/aop_import.py` (mới), `backend/app/spend/models.py` (PLAN_LINE_SOURCES + `fad`, CHECK `ck_bpl_source_v7`,
  cột `l8_code`), `backend/app/database.py` (additive `budget_plan_lines.l8_code` VARCHAR(255) NULL; `ck_bpl_source_v6` vào danh sách CHECK đã gỡ —
  xem cách v5 được gỡ), `backend/app/spend/budget_plan.py` (`USER_SOURCES`, SOURCE_LABELS `fad`: "FAD", refresh), `backend/app/routers/spend_plans.py`
  (2 route + USER_SOURCES ở `_apply_line` / bỏ dòng / xoá dòng, `_line_out.l8Code`, `cols` của revise + `l8_code`),
  `backend/app/excel_budget_plan.py` (bảng "Theo nguồn" lặp theo SOURCE_LABELS; cột Mã L8 ở sheet Chi tiết),
  `backend/app/procurement/dossier.py` (`fad` cùng nhóm "other" với `new`), tests mới `backend/tests/test_spend_aop_import.py`.
- KHÔNG sửa: frontend (T2), `capacity.py`, các module khác.
## Yêu cầu chi tiết
1. Parser thuần `parse(data, year) -> {unit, unitLabel, groups:[{name, kind, defaultSkip}], rows:[{row, group, l8:[...], l8Text, title, value(Decimal|None), owner}], errors:[...], skipped:{noCode, total}}`:
   sheet "Ngân sách" theo norm_text; dòng tiêu đề chứa "L8 Code" + "Categories"; cột năm = ô tiêu đề đúng `Y<year>` (0 hoặc ≥2 → lỗi);
   dòng "Đvt" (norm_text chứa "dvt") quyết đơn vị ("trieu" 10^6, "ty"/"ti" 10^9, "dong" 1, không thấy → unit None);
   nhóm = cột A là số La Mã; dòng có mã L8 (tách ", " / ";") là dòng dữ liệu; "TOTAL" bỏ; ô chữ ở cột năm = lỗi dòng.
   Kind: nhóm chứa "depreciation" → defaultSkip True; "investment" → capex; còn lại opex. Dùng `xlsx_io` đọc (max_cols ≥ 60).
   Mọi dòng có mã đều trống / 0 → lỗi "mở bằng Excel rồi lưu lại" (D-NS4-8).
2. `preview(db, plan, data, cfg, unit=None)`: kế hoạch nháp; trả `sha256`, `rowVersion`, unit đề xuất, nhóm + category mặc định (norm_text trùng tên
   nhóm, lọc theo kind), mỗi dòng: số quy đổi (đồng, nếu có unit), gợi ý đích (D-NS4-6 thứ tự 1 → 3; đích = khoá nguồn `(source, source_id)`
   gom mọi dòng ICO cùng khoá; dòng ICO không có source_id là đích riêng theo id), lựa chọn mặc định (D-NS4-6/11/12), danh sách dòng ICO
   chọn được làm đích (id, tiêu đề, nguồn, base_net, included), tổng: FAD, ICO hiện tại, ICO đã nhận số FAD, ICO Opex chưa là đích;
   `replaceCount` (dòng fad hiện có); `scaleWarning` (tỷ lệ FAD / ICO ngoài 0,1–10).
3. `commit(db, plan, data, cfg, user, request, choices)`: body gồm `sha256`, `rowVersion`, `unit`, `categories: {nhóm: categoryId}`,
   `rows: {row: {action: ico|fad|skip, target: [lineIds]}}`, `confirmScale`. Kiểm sha256 khớp file, rowVersion qua `_touch(..., expected)`,
   id đích thuộc kế hoạch, luật D-NS4-11 (400), D-NS4-12 (chia `money.split` theo base_net cho đích included và không stale, thứ tự sort_order, id;
   nhiều dòng FAD cùng đích thì đích nhận tổng; mỗi dòng đích `amount_mode="manual"`, `amount_net` = phần, `l8_code` = hợp mã).
   Xoá mọi dòng `fad` cũ rồi thêm dòng `fad` mới (D-NS4-10 giá trị mặc định), tất cả một transaction; `MAX_LINES`; audit `spend.plan.import`
   (đếm thêm / cập nhật / bỏ, sha256 — không ghi số tiền từng dòng).
4. Route `POST /api/spend/plans/{plan_id}/import-fad/preview` (multipart file + `unit` tuỳ chọn) và `.../import-fad/commit` (multipart file + `choices` JSON),
   `require_spend("editor")`, file qua `xlsx_io.read_upload`, công việc DB chạy như `spend_import._write` / `_run` (thread) nếu cần. `summary=` tiếng Việt ≤ 80 ký tự.
   Chạy `python backend/scripts/gen_api_client.py` (từ repo root) và giữ file sinh.
5. Thay `"new"` bằng `USER_SOURCES` ở: `budget_plan.refresh` `by_key`, `_apply_line` (creating or l.source in USER_SOURCES), lý do bỏ dòng, xoá dòng.
## Tiêu chí hoàn thành (phải chạy được)
- [ ] `cd backend && python -m pytest tests/test_spend_aop_import.py tests/test_spend_budget_plan.py tests/test_spend_plan_alloc.py tests/test_api_catalog.py tests/test_owner_access.py -q` pass
- [ ] Test có số cụ thể: workbook giả đơn vị triệu (giá trị 120 → 120.000.000 đ) và đồng; cột năm ở hai vị trí khác nhau; mã lặp; dòng TOTAL; thiếu cột năm → 400; hai cột năm → 400; mọi ô trống → 400
- [ ] Khoản Opex yearly 01/07/2026–30/06/2027 100 M, kế hoạch FY 2027 (committed + renewal) + dòng FAD 120 (triệu) chọn `ico` → tổng hai dòng = 120.000.000, chia theo base_net
- [ ] `fad` cho dòng có đích → 400; nhập lại thay dòng fad (không nhân đôi); Làm mới sau nhập: số dòng fad và staleCount không đổi; revise giữ l8_code
- [ ] viewer 403; kế hoạch đã trình 409; sha256 sai 409; file không phải xlsx 415
- [ ] `python -m pyflakes` sạch trên file app đã sửa
## Ghi chú / bẫy đã biết
- `money.split` với tổng trọng số 0 dồn hết vào phần cuối (an toàn).
- `_commit` đổi IntegrityError thành 409.
- Python: /home/user/venv/bin/python. Không chạy toàn bộ test suite (Opus chạy).
