# Mục tiêu
Mục lớn "Quản lý dự án" (thay tab Cải tạo văn phòng): quản lý cả dự án IT và dự án cải tạo văn phòng có hạng mục IT — thông tin, giai đoạn + mốc, báo giá,
tài liệu, biên bản, CO/CQ, chi phí (dự toán / báo giá trúng / thực chi), so sánh chi phí giữa dự án tương đồng, tìm nhanh cả nội dung file.
Quyết định chủ sản phẩm (01/12): 2 loại cố định — Cải tạo văn phòng (giữ chỉ số quy mô hiện có: node, người, m², phòng họp, phòng VC, hub, AP) và Dự án IT
(quy mô tự do: các cặp chỉ số + giá trị do người nhập, so sánh khi trùng tên chỉ số); tiến độ = giai đoạn + mốc (không Gantt / công việc); tìm cả nội dung file
(PostgreSQL full-text trên chữ trích từ PDF có lớp chữ / Excel / docx, không OCR ảnh; SQLite: LIKE dự phòng), nối Ctrl K.

# Ngoài phạm vi
Gantt, công việc / người phụ trách chi tiết, phụ thuộc; OCR ảnh; loại dự án cấu hình được (để sau).

# Hiện trạng tái dùng (không viết song song)
- `spend/renovation.py` + `renovation_projects` / `renovation_cost_groups` / `renovation_costs` (CTVP-<năm>-<số>, 3 loại chi phí, nhóm chi phí chuẩn + bí danh,
  so sánh đơn giá theo node / phòng), `routers/spend_renovations.py`, `report_renovation.py`, `excel_renovation.py`, `spend_renovation.js`.
- Mua sắm: `Vendor`, `QuoteRequest` / `Quotation` (so sánh báo giá), `Proposal` (tờ trình + mẫu docx), `Contract` + đợt thanh toán, `CapexProject`, `SpendFile`
  (kiểm nội dung, kho file qua `shared/blobstore` — RustFS khi bật), phân quyền Chi phí 4 mức (`spend/roles.py`), audit, nhắc hạn (`spend/reminders.py`).
- Tìm kiếm Ctrl K `routers/entities.py::/api/search`; Trung tâm báo cáo (quy tắc 10).

# Thiết kế (đề xuất — Gate 1)
- D1 Mở rộng bảng có sẵn thay vì bảng mới song song: `renovation_projects` → thêm cột additive `kind` (renovation|it, DEFAULT 'renovation'), `phase`, `owner_email`,
  `start_date`, `end_date`, `budget_amount` (VND số nguyên), `scale` (Text JSON cặp chỉ số cho dự án IT; stored_text), `tags`; mã: CTVP-… giữ, dự án IT `DAIT-<năm>-<số>`.
  (Đổi tên bảng / model KHÔNG — quy tắc 4; đổi nhãn giao diện "Dự án".) `floor` NOT NULL + UNIQUE(floor, year) → với dự án IT cần floor rỗng: kiểm cách nới an toàn
  (UNIQUE mới có điều kiện kind = renovation, hoặc giá trị floor = '' cho IT nếu UNIQUE cho phép) — Gate 1 quyết.
- D2 Giai đoạn + mốc: bảng `project_milestones` (project_id, phase, name, due_date, done_at, done_by, note) + giai đoạn chuẩn KHỞI TẠO → KHẢO SÁT → CHÀO GIÁ → PHÊ DUYỆT →
  TRIỂN KHAI → NGHIỆM THU → BÀN GIAO → ĐÓNG; checklist tài liệu bắt buộc theo giai đoạn (cấu hình mặc định trong code); nhắc hạn mốc qua `spend/reminders` (idempotent);
  timeline trên trang.
- D3 Tài liệu dự án: bảng `project_documents` (project_id, category: bao_gia|hop_dong|bien_ban_khao_sat|bien_ban_nghiem_thu|bien_ban_ban_giao|co|cq|ban_ve|khac, title,
  number (số biên bản / số CO/CQ), issued_on, vendor_id, file_id → SpendFile, equipment (model / serial cho CO/CQ), text_index (chữ trích, ≤ 1 MB), created_by/at);
  tải lên qua `spend/files.store` (kiểm nội dung + blobstore). Liên kết (không chép) tới QuoteRequest / Proposal / Contract / CapexProject sẵn có bằng bảng nối
  `project_links` (kind, ref_id).
- D4 Tìm kiếm: trích chữ khi tải lên (pdfplumber có sẵn cho PDF lớp chữ, openpyxl cho xlsx, docx qua zip xml — thư viện có sẵn); PostgreSQL: cột tsvector (simple +
  unaccent nếu có extension — kiểm; không thì chuẩn hoá bỏ dấu bằng `shared/text.norm_text` lưu cột `text_norm`) + GIN index; SQLite: LIKE trên text_norm. API
  `/api/projects/search?q=` (quyền Chi phí viewer) trả dự án / tài liệu / đoạn trích (đã escape); Ctrl K thêm nhóm "Dự án".
- D5 So sánh chi phí: cải tạo giữ thuật toán hiện có (đơn giá / node, / phòng, theo nhóm chi phí); dự án IT: tổng theo nhóm chi phí + đơn giá theo chỉ số quy mô trùng
  tên (vd "host", "TB", "user"), lọc dự án tương đồng theo loại + tag + quy mô ±50 %; biểu đồ.
- D6 Giao diện: mục lớn "Quản lý dự án" trong MENU (miền Tài chính hoặc mục riêng — Gate 1), tab: Danh sách dự án · So sánh chi phí · Tài liệu & CO/CQ · Mốc sắp tới;
  trang chi tiết dự án: thông tin + quy mô, timeline giai đoạn / mốc + checklist, chi phí 3 loại, báo giá / tờ trình / hợp đồng / thanh toán liên kết, tài liệu theo
  loại; PATH_ALIASES giữ đường dẫn cũ `#/procure/renovations`.
- D7 Báo cáo: PDF hồ sơ dự án + Excel so sánh (mở rộng report_renovation / excel_renovation), Trung tâm báo cáo (quy tắc 10).
- D8 Quyền: theo vai Chi phí (viewer xem, editor sửa, approver duyệt mốc nghiệm thu / đóng, admin cấu hình); audit mọi ghi.

# Task (sau Gate 1)
P-01 schema + model + migration dự án IT (D1) · P-02 mốc + checklist + nhắc hạn (D2) · P-03 tài liệu + CO/CQ + liên kết (D3; dùng chung bảng `doc_items` của Hồ sơ chứng từ — `bundle_id` NULL = tài liệu tải lẻ, 12 mã loại `spend/models.py::DOC_CATEGORIES`, `doc_links` FK project_id; không tạo bảng tài liệu thứ hai) · P-04 trích chữ + tìm kiếm + Ctrl K (D4) ·
P-05 so sánh chi phí (D5) · P-06 giao diện + menu + alias (D6) · P-07 báo cáo + Trung tâm báo cáo + docs (D7).
Làm SAU: tab Lưu trữ dữ liệu, kho file B-02 / B-03.

# Quyết định chủ sản phẩm (01/12/2026)
- D-Q1: Dự án IT (DAIT) = lớp hồ sơ trên Capex: `capex_project_id` nullable; dự toán / thực chi đọc từ Capex + hợp đồng + thanh toán; nhập tay chỉ khi không có Capex.
- D-Q3: Đoạn trích nội dung file không đưa vào Hỏi ICO / MCP; Ctrl K chỉ tên + mã.

# PR1 (01/12/2026): P-01 backend lõi + so sánh IT, P-06a giao diện. Quyết định thêm:
- D9 dự án IT không gắn Capex nhập 3 số tổng (`manual_estimate/awarded/actual`) — không dùng nhóm chi phí cải tạo cho IT ở PR1.
- D10 không quy đổi VAT giữa Capex (net) và thanh toán (sau VAT); trả cờ `vatMixed` để giao diện ghi chú.

# PR2 (05/12/2026): P-02 giai đoạn + mốc + checklist + nhắc hạn
- D11 Giai đoạn chuẩn (mã → nhãn): init KHỞI TẠO · survey KHẢO SÁT · quote CHÀO GIÁ · approve PHÊ DUYỆT · execute TRIỂN KHAI · accept NGHIỆM THU ·
  handover BÀN GIAO · closed ĐÓNG. Cột additive `renovation_projects.phase VARCHAR(10) DEFAULT 'init'` + CHECK; `status` cũ giữ nguyên (đóng / mở lại
  qua endpoint có sẵn đặt phase = closed / execute). Đổi phase = editor; vào accept / handover / closed = approver (D8).
- D12 Bảng `project_milestones` (project_id FK CASCADE, phase, name, due_date, done_at, done_by, note, seq, created_by/at). Đánh dấu xong mốc của phase
  accept / handover = approver; còn lại editor. Audit mọi ghi (cách spend đang làm).
- D13 Checklist tài liệu theo giai đoạn = hằng trong code (`PHASE_DOCS`: quote → quotation; approve → contract; accept → acceptance; handover → handover, co, cq),
  trạng thái đọc từ `doc_items` qua `doc_links.project_id` (đã có) — một truy vấn, không bảng mới. Tải tài liệu lẻ vào dự án là P-03.
- D14 Nhắc hạn: mốc chưa xong có hạn ≤ 14 ngày / quá hạn → Inbox nguồn `spend` (warn ≤ 14, bad ≤ 3, crit quá hạn) + `/api/agenda` (kind `milestone`);
  không email (Gate 1 F7). Chỉ dự án chưa đóng.
- D15 Giao diện: khối "Tiến độ" trên chi tiết dự án (dải giai đoạn + bảng mốc + checklist), không thêm tab "Mốc sắp tới" (Inbox / Lịch hạn đã có).

# Thứ tự làm (chủ sản phẩm, 05/12/2026)
PR2 (P-02, xong) → P-03 → P-04 → P-07 → P-05 → rà soát việc tồn đọng → Blobstore pha 4 (`.vibe/PLAN-blobstore.md`) → `/impeccable critique` toàn bộ dự án; mỗi phần một PR, merge khi CI xanh.

# P-03 (05/12/2026): tài liệu dự án + CO/CQ
- D16 Tài liệu tải lẻ = `DocItem` `bundle_id` NULL + cột additive `doc_items.project_id` (FK renovation_projects, nullable, index) — mỗi tài liệu lẻ thuộc đúng một dự án.
  Không đổi `doc_links` (vẫn nối bundle). Không tạo bảng tài liệu thứ hai (Gate 1 F8 / D3).
- D17 Tải lên qua `spend/files.store` (PDF / docx / xlsx, kiểm nội dung, kho file); loại = 12 mã `DOC_CATEGORIES`; trường: tiêu đề, số, ngày, NCC (`vendor_id` hoặc tên), số tiền,
  serial (CO / CQ, danh sách JSON có sẵn `serials`). Editor tải / sửa / xoá (xoá → `files.remove` sau commit); viewer xem / tải về. Dự án đã chốt: chỉ approver ghi.
- D18 Danh sách tài liệu trên chi tiết dự án = tài liệu lẻ + tài liệu hiện hành của hồ sơ chứng từ nối `project_id` (đọc, mở hồ sơ để sửa), gom theo loại; lọc CO / CQ theo serial.
- D19 Checklist tính cả tài liệu lẻ; thêm nguồn sẵn có (Gate 1 Q1): `quotation` = có báo giá trong gói báo giá của dự án; `contract` = có hợp đồng gắn `capex_project_id` của dự án.
- D20 Xoá dự án: 409 khi còn tài liệu lẻ (giống gói báo giá) — không xoá file ngầm.
- Ngoài P-03: trích chữ / tìm kiếm (P-04), báo cáo (P-07).

# P-04 (05/12/2026): trích chữ + tìm trong nội dung file dự án (theo Gate 1 F3–F6 đã chốt 01/12 — không chạy lại Gate 1)
- D21 Bảng mới `spend_file_text` (file_id PK FK spend_files ON DELETE CASCADE, status ok|empty|error|skipped, text (bản gốc có dấu, cắt ≤ 200.000 ký tự),
  text_norm (`shared/text.norm_text(text)`), pages, error (≤ 255, tiếng Việt, không stack), extracted_at). Bảng mới → `create_all`, không cột additive.
  Không có dòng = chưa trích. File bị purge (`contracts.py` đặt purged_at) → xoá dòng chữ cùng lúc.
- D22 Trích ở tiến trình con: thêm op `text` vào `shared/pdf_sandbox.py` (đã có RLIMIT_AS + timeout + giới hạn 2 tiến trình): PDF lớp chữ qua pypdfium2
  (≤ 100 trang), docx qua python-docx (đoạn + bảng), xlsx qua openpyxl read_only (giá trị ô, ≤ 10 sheet × 5.000 dòng); `xlsx_io.guard_zip` cho docx/xlsx
  trước khi mở. Không OCR.
- D23 Job leader `filetext` (sau `blob` trong vòng poll, `jobruns.timed`): mỗi vòng ≤ 20 file chưa có dòng, chưa purge, mới nhất trước; lỗi một file →
  dòng status error (không thử lại vòng sau; thử lại = xoá dòng). Idempotent hai pod: INSERT, đụng PK thì bỏ qua.
- D24 `GET /api/spend/projects/search?q=` (require_spend viewer; route trong `routers/spend_renovations.py`), 2–80 ký tự: dự án khớp mã / tên + tài liệu của dự án
  có chữ khớp (`text_norm LIKE`) — tài liệu lẻ (`doc_items.project_id`), item hiện hành tin cậy của hồ sơ liên kết, báo giá có file trong gói báo giá của dự án.
  Trả tối đa 30 tài liệu: mã + tên dự án, loại / tiêu đề tài liệu, tên file, đoạn trích ≤ 160 ký tự quanh chỗ khớp (cắt từ `text`). shortcut: LIKE quét
  toàn bảng — thêm pg_trgm GIN khi > ~20.000 file.
- D25 Giao diện: ô "Tìm trong dự án và tài liệu" trên danh sách Quản lý dự án; kết quả bảng (Dự án · Tài liệu · Đoạn trích) — mọi chuỗi qua `esc`, chỗ khớp tô
  bằng `<mark>` dựng sau khi escape. Ctrl K giữ như hiện có (tên + mã, đã có CTVP / DAIT) — không đưa đoạn trích vào Ctrl K / Hỏi ICO / MCP (D-Q3).
- Task: P-04a (bảng + sandbox op + job + purge + test) → P-04b (API + giao diện + docs + test). Rủi ro Cao: schema, xử lý file không tin cậy → Gate 2 sau P-04a.

# P-07 (05/12/2026): báo cáo Quản lý dự án + Trung tâm báo cáo (D7)
Hiện có: Hồ sơ dự án PDF / Excel theo từng dự án (`report_renovation.py`, `excel_renovation.py`, `record:spend-renovations`) — chưa có giai đoạn / mốc / checklist / tài liệu (P-02, P-03), và chưa có báo cáo toàn danh mục.
- D26 Hồ sơ dự án (PDF + Excel, cả IT và cải tạo) thêm: giai đoạn hiện tại + dải giai đoạn, bảng mốc (tên, giai đoạn, hạn, xong ngày / người, trạng thái quá hạn), checklist tài liệu theo
  giai đoạn (có / thiếu), danh sách tài liệu (loại, tiêu đề, số, ngày, NCC, số tiền, serial, nguồn). Không đưa chữ trích / đoạn trích (D-Q3). Một nguồn số: `build_detail` (bỏ cờ bỏ qua tài liệu
  khi xuất — `_progress` chỉ bỏ `canEditDocs` / quyền khi không có user). Excel: thêm sheet "Tiến độ" và "Tài liệu".
- D27 Báo cáo mới "Danh mục dự án" (PDF + Excel) — toàn bộ dự án (lọc loại / năm / trạng thái mở-đóng như trang): mỗi dự án một dòng — mã, tên, loại, năm, giai đoạn, trạng thái,
  giá trị chính (cùng quy tắc `rnMain`: thực chi khi đã đóng → báo giá trúng → dự toán), mốc kế tiếp + hạn, số mốc quá hạn, tài liệu checklist còn thiếu đến giai đoạn hiện tại.
  PDF: thẻ số (số dự án theo giai đoạn, mốc quá hạn, dự án thiếu tài liệu), bảng dự án; trang đầy theo quy tắc pdf-report. Một nguồn số: `rv.portfolio(db, kind, year, status)` dùng cho
  cả hai định dạng (không truy vấn theo từng dự án — gom mốc / checklist theo lô).
  API `GET /api/spend/renovations/portfolio.pdf|xlsx` (Chi phí viewer); `exports.py` 2 dòng group `renovation`, center `"rn-portfolio-pdf"` / `"rn-portfolio-xlsx"`, archive PDF True;
  thẻ "Danh mục dự án" trong nhóm Tài chính của `#viewReports` + `RPT_ACTIONS`; nút PDF / Excel trên trang danh sách Quản lý dự án; docs mục Trung tâm báo cáo + Quản lý dự án.
- Task: P-07a (portfolio service + 2 file + API + Trung tâm báo cáo + nút trang + test) · P-07b (thêm tiến độ / tài liệu vào hồ sơ dự án PDF / Excel + test).
- Sau Gate 1 (P-07): danh mục chỉ Excel (`portfolio.xlsx`, archive False, center "rn-portfolio-xlsx"); xem CHALLENGES Gate 1 P-07 F1–F8. Thứ tự: P-07b (hồ sơ) → P-07a (danh mục).

# P-05 (05/12/2026): so sánh chi phí — phần còn lại của D5
Đã có từ PR1 / P-01: cải tạo so theo nhóm chi phí với dự án lịch sử chọn tay (`rv.compare`); IT so đơn giá theo chỉ số quy mô trùng tên với trung vị (`rv.compare_it`, lọc cùng thẻ cấu hình,
ngưỡng ±15 %); bảng trên trang + PDF / Excel hồ sơ. Còn thiếu so với D5: lọc "tương đồng theo quy mô ±50 %" và biểu đồ.
- D28 IT: tuỳ chọn "Chỉ dự án quy mô tương đồng" — dự án so chỉ giữ khi MỌI chỉ số chung có giá trị trong [0,5×; 1,5×] giá trị của dự án hiện tại (hằng `SCALE_BAND = 0.5`, thuần trong
  `compare_it(..., similar=False)`); tham số `similar` trên `GET /renovations/{code}` như `sameTags`; nhãn cho biết số dự án bị loại. Kết hợp được với cùng thẻ.
- D29 Biểu đồ trên trang chi tiết IT: mỗi chỉ số một biểu đồ cột ngang đơn giá (dự án hiện tại tô màu nhấn, dự án so màu trung tính, đường trung vị) bằng Chart.js có sẵn (vendor, theo
  `chartPalette` / token, không màu mới); dữ liệu = `compare.metrics[*].peers` đã có (thêm `name` của peer). Cải tạo: biểu đồ cột cho mỗi khối (Cabling / Network / VC) chỉ số chính
  hiện tại vs dự án lịch sử đã chọn, từ số `compare` đã có. Không thêm số mới phía JS (quy tắc 3 tinh thần: số do backend tính).
- D30 PDF / Excel hồ sơ ghi bộ lọc đã dùng (cùng thẻ / quy mô tương đồng) — hồ sơ xuất dùng mặc định (không lọc) như hiện tại, chỉ thêm dòng ghi chú bộ lọc. Không vẽ biểu đồ trong PDF lần này.
- Task: P-05a (backend `similar` + test số liệu cụ thể) → P-05b (biểu đồ + tuỳ chọn trên trang; ui_audit).
- Sau Gate 1 (P-05), xem CHALLENGES Gate 1 P-05:
  - D28 sửa: lọc **theo từng chỉ số** — peer vào dòng chỉ số k khi giá trị k của cả hai > 0 và giá trị peer trong [0,5×; 1,5×] giá trị hiện tại (so bằng `Decimal`, gồm biên).
    Trả `similar`, `band`, `excludedByTags` (tổng) và `excludedBySize` (mỗi chỉ số). `exceeds` chỉ bật khi ≥ 2 dự án có đơn giá (sửa cả hành vi cũ n = 1).
  - D29 sửa: **một** biểu đồ cột ngang + `<select>` chỉ số (mặc định chỉ số lệch nhiều nhất), tối đa 12 dự án gần trung vị nhất; trục = mã dự án, dự án hiện tại
    ghi "· dự án này" (không chỉ phân biệt bằng màu); màu `chartPalette()` (series[0] / other); trung vị bằng `annotationThreshold` màu trung tính; tooltip có loại tiền.
    Cải tạo: không thêm biểu đồ (bảng đã có cột từng dự án + min / max / trung vị) — Rejected.
  - D30: Deferred — file xuất vẫn không lọc; truyền bộ lọc xuống file xuất làm sau nếu chủ sản phẩm cần (lệch đã có sẵn với `sameTags`).
  - Ngoài phạm vi (D5 / D6 / D7 gốc): IT "tổng theo nhóm chi phí" (dự án IT không có nhóm sau F1 Gate 1 P-01); tab "So sánh chi phí" riêng (so cần một dự án mốc → trang chi tiết là chỗ đúng);
    "Excel so sánh" (hồ sơ Excel đã có bảng so).
