# Mục tiêu
ICO tự lập **bộ hồ sơ mua sắm năm sau** (một bộ cho cả năm) từ Kế hoạch năm sau: tờ trình tổng gửi lãnh đạo + phụ lục từng
hạng mục (mở rộng host, thay thiết bị cũ, gia hạn bảo hành, nâng cấp phiên bản hết hỗ trợ, license), mỗi hạng mục có lý do bằng số,
cấu hình, BOM, dự toán. Người làm chỉ sửa (trên các dòng của Kế hoạch năm sau) và duyệt.

# Quyết định của người dùng (30/11)
- U1 Một bộ cho cả năm (không tách hồ sơ từng hạng mục).
- U2 Giá: báo giá NCC đã có (giá gần nhất / trung vị của cùng model trong báo giá đã xác minh ≤ 18 tháng); không có → để trống,
  đánh dấu "cần báo giá"; người dùng sửa được. Không AI.
- U3 Cấu hình / BOM host mở rộng: admin chọn một cấu hình máy chủ trong báo giá NCC đã nhập làm **cấu hình chuẩn**; BOM = các dòng
  của cấu hình đó × số host; CPU / RAM của dự báo số host lấy theo cấu hình đó.
- U4 Tờ trình: điền mẫu .docx sẵn có của Chi phí (`proposal_doc.fill`) + PDF hồ sơ có hình theo phong cách báo cáo Điều hành.

# Ngoài phạm vi
- Tách hồ sơ từng hạng mục; AI ước lượng giá; danh mục linh kiện (part catalogue); gửi tờ trình qua luồng duyệt Proposal.
- Đổi cách `apply()` tạo Capex (vẫn một khoản / dòng).

# Hiện trạng (bản đồ code, đã đọc)
- `spend/budget_plan.py`: `BudgetPlan` / `BudgetPlanLine` (source capacity / license / lifecycle / warranty / replace / extend /
  renewal / committed / capex / new; `detail` text 1000; `plan_assets` JSON serial), `suggest` / `refresh` / `summary`, Excel.
  Dòng replace / warranty / lifecycle hiện 0 đ.
- `itsm/annual.py` + `planning.forecast`: số host theo cụm với `DEFAULT_PARAMS` host chuẩn (2×16C / 512 GB, `unitPrice` nhập tay);
  `push()` chụp `ItsmYearPlan.pushed` → dòng capacity / license.
- Giá: `GET /spend/quotes/price-history` (`routers/spend_quotes.py:1088`) tìm ILIKE trên báo giá Chi phí đã xác minh — chưa có hàm
  dùng chung; báo giá giải pháp `sol_vendor_quote*` có cấu hình máy chủ + dòng pn / giá (`solution/service.excel_input` → dạng BOM).
- BOM: `excel_bom.build_bom_xlsx(configs)` nhận cấu hình tổng hợp.
- Tờ trình: `spend/proposal_doc.fill(template, header, recipients, content, data_table)` + mẫu `ProposalTemplate`.

# Ràng buộc & quyết định thiết kế (sau Gate 1 — CHALLENGES-procurement.md)
- D1 Không bảng mới. `procurement/dossier.build(db, plan)` một nguồn số cho trang / PDF / Excel BOM / .docx. Hạng mục capacity đọc
  `ItsmYearPlan.pushed` (mở rộng JSON: profile, `standardConfigId`, tỷ giá, % trước / sau từng cụm), không gọi `annual.build` sống;
  kế hoạch không còn draft → lý do lấy `line.detail` / `plan_assets`, số sống chỉ minh hoạ "tại ngày xuất"; cảnh báo khi N host của
  snapshot ≠ dòng. Bìa PDF in `KH-<năm>-v<n>`, trạng thái, giờ xuất; PDF vào Kho báo cáo.
- D2 Cấu hình chuẩn = hành động **chép** vào tham số năm của Nhu cầu hạ tầng (`itsm_year_plan.params`): admin chọn một cấu hình máy chủ
  của báo giá giải pháp `checked`, đủ CPU / RAM (thiếu → 422), nhập tỷ giá (lưu kèm ngày); ICO chép sockets / coresPerSocket / ramGB /
  unitPrice (một máy, chuẩn hoá theo `service.totals` / `_mult`, VND = USD × tỷ giá; dòng license / support của cấu hình tách khỏi đơn
  giá host) + `standardConfigId` + tỷ giá vào params (thêm khoá vào `clean_inputs`). `annual.build` / `planning.forecast` không đổi.
  Hồ sơ cảnh báo khi cấu hình nguồn đã đổi / bị xoá. Quyền = quyền lưu tham số năm hiện có.
- D3 Giá: `spend/prices.py::price_for(db, model, unit)` — khớp **đúng model đã chuẩn hoá** (bằng nhau), cùng đơn vị, dòng item, báo giá
  Chi phí đã xác minh ≤ 18 tháng (VND qua `fx_rate` của báo giá); trả {latest, median, n, nguồn[]}; n < 2 → "tham khảo". v1 không dùng
  dòng báo giá giải pháp. Endpoint price-history giữ hành vi tìm tự do, chỉ dùng chung phần đổi VND + thống kê (test hồi quy).
  Warranty: giá Opex bảo hành đã trả cho chính service tag / cùng model (`dc_assets.opex_links`, `hw_warranty`). Lifecycle: "Cần báo giá".
  **Không tự ghi** vào dòng: hồ sơ hiển thị gợi ý + nguồn, nút "Dùng giá này" ghi `amount_net`, `amount_mode=manual`, nguồn vào `note`.
- D4 Lý do bằng số (như cũ) — capacity từ snapshot (D1).
- D5 Đầu ra: trang (tab Kế hoạch năm sau), PDF ≥ 85 %, Excel BOM (USD; BOM × tỷ giá = unitPrice × N; lệch với dòng sửa tay thì hiển
  thị), exports + Trung tâm báo cáo nhóm Chi phí. Quyền xem = quyền xem Kế hoạch năm sau (Chi phí viewer, như price-history).
- D6 .docx làm sau cùng: ánh xạ tất định — intro = đoạn tổng; mục chi phí (`_COST`) = bảng dự toán; mục editable đầu tiên khác chi phí =
  gạch đầu dòng lý do; phần còn lại giữ "[Cần soạn]" (nói rõ trên trang). Người dùng chọn mẫu (kind A / B) lúc xuất; trả thẳng bằng
  `downloads.attachment`, không lưu bảng Proposal.
- D7 Tiền VND số nguyên `shared/money.py` (skill spend-module). Demo seed cần một báo giá giải pháp `checked` có cấu hình máy chủ (A1).
- Q1 / Q2 kiểm trong M-03 bằng test (push → duyệt → push lại; `fiscal_start_month = 4`).

# Tiêu chí hoàn thành
- [ ] Demo: kế hoạch năm sau có ≥ 1 dòng mỗi loại → hồ sơ có 5 hạng mục, mỗi hạng mục lý do + dự toán; host mở rộng có BOM = dòng
      cấu hình chuẩn × N, tổng khớp dòng capacity.
- [ ] `price_for` test số liệu (gần nhất / trung vị / ngoài 18 tháng bị bỏ / USD đổi tỷ giá); dòng không giá → "Cần báo giá".
- [ ] PDF lấp ≥ 85 % (`test_pdf_fill`), .docx mở được, Excel BOM có công thức; Trung tâm báo cáo pass.
- [ ] `python -m pytest tests -q` pass; UI audit 1440 + 390 TỔNG 0.

# Task (sau Gate 1)
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| M-01 | `spend/prices.py` (price_for khớp chặt + phần dùng chung với price-history) + test | — | TB | todo |
| M-02 | Áp cấu hình chuẩn vào tham số năm (API + nút ở Nhu cầu hạ tầng) + mở rộng snapshot `pushed` + demo seed | — | TB | todo |
| M-03 | `procurement/dossier.build` (5 hạng mục, lý do, dự toán, gợi ý giá, BOM, cảnh báo lệch) + "Dùng giá này" + test Q1 / Q2 | M-01, M-02 | TB | todo |
| M-04 | PDF + Excel BOM + exports / Trung tâm báo cáo | M-03 | TB | todo |
| M-05 | Trang hồ sơ (tab Kế hoạch năm sau), docs | M-03, M-04 | TB | todo |
| M-06 | .docx tờ trình (D6) | M-03 | TB | todo |
