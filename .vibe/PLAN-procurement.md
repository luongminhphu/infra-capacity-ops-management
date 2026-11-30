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

# Ràng buộc & quyết định thiết kế
- D1 **Không bảng mới cho hồ sơ**: hồ sơ = hàm thuần dựng từ một `BudgetPlan` (năm tài chính, phiên bản đang xem) + dữ liệu nguồn
  lúc xuất; sửa = sửa dòng kế hoạch như hiện nay (số tiền tay, ghi chú, bỏ chọn). Một nguồn số `procurement/dossier.py::build(db, plan)`
  cho trang, PDF, Excel BOM, .docx (quy tắc 10 / 12).
- D2 Cấu hình chuẩn: cài đặt `app_settings` `procurement.standard_config` = id cấu hình máy chủ của báo giá giải pháp (admin Chi phí
  chọn trên trang hồ sơ); khi có, `annual` dùng CPU / RAM của nó cho host profile (thay `DEFAULT_PARAMS`) và đơn giá = tổng cấu hình
  (đổi tỷ giá theo báo giá); không có → giữ hành vi cũ.
- D3 Giá: hàm dùng chung `spend/prices.py::price_for(db, model|text, since)` → {unitPriceVnd, median, n, vendor, date, source} trên
  báo giá Chi phí đã xác minh + dòng báo giá giải pháp, ≤ 18 tháng; endpoint price-history cũ chuyển sang dùng nó. Dòng 0 đ của
  replace (model thiết bị → cấu hình chuẩn nếu là máy chủ), warranty (mỗi service tag: giá gia hạn gần nhất theo model / "warranty"),
  lifecycle (license / dịch vụ nâng cấp) được **gợi ý giá** trong hồ sơ, kèm nguồn; không ghi đè số tay. Không tìm được → "Cần báo giá".
  Gợi ý giá có ghi vào dòng kế hoạch (`amount_mode=auto`) không — câu hỏi cho Gate 1.
- D4 Lý do bằng số mỗi hạng mục, đọc từ module sẵn có: capacity → `annual.build` (cụm, % trước / sau, VM chờ cấp từ ServiceDesk);
  replace → `dc_assets` (tuổi, model, SN); warranty → `hardware/warranty` (service tag, ngày hết hạn); lifecycle → `lifecycle.report`
  (phiên bản, ngày EoGS, số host); license → `annual._license` (core).
- D5 Đầu ra: trang "Hồ sơ mua sắm năm sau" (dưới Chi phí → Kế hoạch năm sau, tab mới), PDF tờ trình tổng + phụ lục (≥ 85 % mỗi trang,
  hình as-is / to-be như báo cáo Điều hành), Excel BOM (`build_bom_xlsx`), .docx (mẫu Proposal đã chọn, `fill`); khai `exports.py`
  + Trung tâm báo cáo nhóm Chi phí (quy tắc 10). Quyền: xem theo quyền Kế hoạch năm sau; đặt cấu hình chuẩn = Chi phí admin.
- D6 Tiền VND số nguyên, `shared/money.py` (skill spend-module).

# Tiêu chí hoàn thành
- [ ] Demo: kế hoạch năm sau có ≥ 1 dòng mỗi loại → hồ sơ có 5 hạng mục, mỗi hạng mục lý do + dự toán; host mở rộng có BOM = dòng
      cấu hình chuẩn × N, tổng khớp dòng capacity.
- [ ] `price_for` test số liệu (gần nhất / trung vị / ngoài 18 tháng bị bỏ / USD đổi tỷ giá); dòng không giá → "Cần báo giá".
- [ ] PDF lấp ≥ 85 % (`test_pdf_fill`), .docx mở được, Excel BOM có công thức; Trung tâm báo cáo pass.
- [ ] `python -m pytest tests -q` pass; UI audit 1440 + 390 TỔNG 0.

# Task (dự kiến, chốt sau Gate 1)
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| M-01 | `spend/prices.py::price_for` + endpoint price-history dùng lại + test | — | TB | todo |
| M-02 | Cấu hình chuẩn (setting, chọn trên UI, annual dùng CPU / RAM / giá) | M-01 | Cao (số liệu planning) | todo |
| M-03 | `procurement/dossier.build` (hạng mục, lý do, dự toán, gợi ý giá, BOM) + test | M-01, M-02 | TB | todo |
| M-04 | PDF tờ trình + phụ lục, Excel BOM, .docx, exports / Trung tâm báo cáo | M-03 | TB | todo |
| M-05 | Trang hồ sơ (tab Kế hoạch năm sau), docs | M-03, M-04 | TB | todo |
