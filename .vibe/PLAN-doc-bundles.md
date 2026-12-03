# Mục tiêu
Module mới **Hồ sơ chứng từ** (mục riêng ở miền Tài chính). Người dùng tải lên một file scan PDF tổng (Đề nghị thanh toán, hợp đồng / phụ lục, hoá đơn,
phiếu bảo hành, warranty, CO, CQ, biên bản bàn giao, chứng nhận dịch vụ / nghiệm thu, báo giá…). AI đề xuất cách chia trang theo loại tài liệu + thông tin
chính, người xem ảnh thu nhỏ từng trang và sửa ranh giới, rồi hệ thống tách thành từng file PDF nhỏ. Bộ hồ sơ có tiêu đề mới, hoặc liên kết vào dự án
(Quản lý dự án DAIT / CTVP), hợp đồng / đợt thanh toán, dự án Capex đã có.

# Quyết định chủ sản phẩm (03/12/2026)
- Q1 Nhận dạng: AI đề xuất (Claude đọc PDF qua `ai_platform.run`, như đọc hoá đơn A9), người duyệt trước khi tách. AI tắt / hết hạn mức → chia tay.
- Q2 Liên kết: dự án (`renovation_projects`, DAIT / CTVP), hợp đồng / đợt thanh toán, Capex — chọn được nhiều.
- Q3 Vị trí: mục riêng "Hồ sơ chứng từ" trong miền Tài chính (MENU).
- Q4 Loại tài liệu: danh sách cố định trong code (12 loại).

# Ngoài phạm vi
OCR tại chỗ; tìm kiếm nội dung chữ trong file scan (không có lớp chữ); chỉnh sửa / xoay / ghép trang ngoài việc tách theo khoảng; chữ ký số; gửi file ra ngoài.

# Hiện trạng tái dùng
- `spend/files.py::store` / `read_upload` / `finalize` / `discard` (kiểm nội dung bằng `shared/filetype`, kho `shared/blobstore`, bảng `spend_files`).
- `shared/ai_transport.complete_json_pdf` + `ai_platform.run` (chính sách, hạn mức, `ai_runs`, `PROMPT_VERSIONS`) — mẫu A9 `ai_advanced.py` đọc hoá đơn.
- `pypdfium2` 5.x đã cài (phụ thuộc của pdfplumber) — tách trang (`PdfDocument.new` + `import_pages` + `save`) và vẽ ảnh thu nhỏ (`render`). Ghim vào requirements.
- Phân quyền Chi phí 4 mức `spend/roles.py` (`require_spend`), audit `_Audited`, mã theo năm tài chính (mẫu `CTVP-`, `BG-`).
- Đợt thanh toán có checklist `payment_documents` (name, file_id, done) — file con tự điền dòng checklist trùng loại.
- Ctrl K `routers/entities.py::/api/search`.

# Thiết kế (đề xuất — Gate 1)
- D1 Bảng mới (gói `spend/`, `create_all`, không đổi bảng cũ):
  - `doc_bundles`: id, code `HSCT-<FY>-<số>` UNIQUE, title, file_id → spend_files (bản gốc), page_count, status `uploaded|analyzing|review|split|failed`
    (CHECK), analyze_note, ai_run_id nullable, split_at, row_version, audit (_Audited).
  - `doc_items`: id, bundle_id (CASCADE), seq, category (CHECK 12 mã), page_from, page_to (CHECK 1 ≤ from ≤ to), title, doc_number, issued_on (Date),
    vendor_name, amount (BigInteger VND nullable), serials (Text JSON list, stored_text), confidence (`high|medium|low|manual`), file_id → spend_files
    (file con, NULL tới khi tách), source `ai|manual`. UNIQUE(bundle_id, seq).
  - `doc_links`: bundle_id (CASCADE), target_kind `project|contract|payment|capex` (CHECK), target_id, UNIQUE(bundle_id, target_kind, target_id); kiểm
    target tồn tại khi ghi (không FK đa hình).
- D2 Loại tài liệu cố định: `payment_request` Đề nghị thanh toán · `contract` Hợp đồng · `contract_annex` Phụ lục hợp đồng · `invoice` Hoá đơn ·
  `warranty_slip` Phiếu bảo hành · `warranty_cert` Warranty (hãng) · `co` CO · `cq` CQ · `handover` Biên bản bàn giao · `acceptance` Chứng nhận dịch vụ / nghiệm thu ·
  `quotation` Báo giá · `other` Khác. Map sang tên dòng checklist thanh toán bằng từ khoá (vd invoice ↔ "hoá đơn").
- D3 Luồng:
  1. `POST /api/doc-bundles` (multipart: file + title | liên kết) → `files.store` PDF (giới hạn 50 MB, ≤ 300 trang, PDF có mã hoá / hỏng → 422) → bundle `uploaded`.
  2. `GET /api/doc-bundles/{code}/pages/{n}.png?w=` ảnh thu nhỏ (pypdfium2 render, rộng ≤ 600 px, cache-control private, lru nhỏ trong tiến trình).
  3. `POST /api/doc-bundles/{code}/analyze` → `ai_platform.run(task "doc_split")`: gửi PDF theo lô ≤ 40 trang (giới hạn API), mỗi lô trả
     `segments[{from,to,category,title,docNumber,issuedOn,vendor,amount,serials,confidence}]`; code ghép lô (đoạn cắt ở biên lô cùng loại thì nối), kiểm phủ
     kín 1..N không chồng; lỗi / AI tắt → status `review` với một đoạn `other` 1..N để chia tay. Chạy nền? — 300 trang × vài lô có thể > 60 s → Gate 1 quyết
     (đề xuất: request đồng bộ ≤ 40 trang; lớn hơn chạy luồng nền + bảng trạng thái, trang poll).
  4. Người sửa đoạn trên giao diện (ảnh thu nhỏ theo lưới, bấm giữa hai trang để cắt / nối, chọn loại, sửa số / ngày / NCC / số tiền) → `PUT …/items` (kiểm phủ kín).
  5. `POST …/split` → cắt từng đoạn bằng pypdfium2 → `files.store` mỗi file con (tên `<code>-<seq>-<loại>.pdf`) → status `split`. Idempotent: tách lại thay file
     con cũ (file cũ giữ bản ghi, `purged` theo chính sách hiện có).
  6. Liên kết: `PUT …/links` (dự án / hợp đồng / đợt thanh toán / Capex). Đợt thanh toán: điền `payment_documents.file_id` + done cho dòng trùng loại còn trống
     (không ghi đè dòng đã có file).
- D4 Giao diện: MENU miền Tài chính thêm mục "Hồ sơ chứng từ" (icon `files`), tab Danh sách · (chi tiết qua `spPaneOrDialog`): kết luận (N tài liệu đã tách,
  M loại, liên kết), lưới trang, danh sách tài liệu con (tải về từng file), liên kết. Trang dự án / hợp đồng / đợt thanh toán / Capex thêm khối "Hồ sơ chứng từ"
  liệt kê tài liệu con được liên kết. Ô file `uiDropzone`; ô ngày `input[data-date]`; số tiền theo helper spend.
- D5 Quyền: viewer xem / tải, editor tải lên / phân tích / sửa / tách / liên kết, admin xoá bộ hồ sơ. Mọi ghi có audit. AI theo chính sách `ai_platform`
  (nhà cung cấp tắt → nút Phân tích ẩn, ghi chú chia tay).
- D6 Bảo mật: PDF không tin cậy — kiểm magic + kích thước + số trang trước khi pypdfium2 mở; từ chối PDF mã hoá; render trong tiến trình có giới hạn kích thước ảnh;
  tên file tải về qua `downloads.attachment()`; dữ liệu AI trả về coi là dữ liệu (escape khi hiển thị, kiểm kiểu / phạm vi trang). Không đưa nội dung vào Hỏi ICO / MCP
  (D-Q3 dự án).
- D7 Không có file xuất báo cáo mới → không cần Trung tâm báo cáo. Ctrl K tìm theo mã / tiêu đề bộ hồ sơ.

# Tiêu chí hoàn thành
- [ ] Test có số: ghép đoạn AI qua biên lô; kiểm phủ kín / chồng / lỗ; tách PDF 12 trang thành 3 file có 4 + 5 + 3 trang (đếm lại bằng pypdfium2); PDF mã hoá /
  quá trang → 422; quyền viewer không ghi được; liên kết đợt thanh toán điền đúng dòng checklist, không ghi đè; AI tắt → một đoạn `other`.
- [ ] `python -m pytest tests -q -m "not slow"` pass; tsc 0 lỗi; ui_audit trang mới 1440 + 390 sáng / tối sạch.
- [ ] Hướng dẫn chi tiết có mục mới; CLAUDE.md bản đồ code có dòng mới.

# Sau Gate 1
Xem `.vibe/CHALLENGES-doc-bundles.md` (C-1…C-10): một bảng tài liệu chung với P-03, FK thật cho liên kết, checklist nhận bản sao + người xác nhận, pdfium trong tiến trình con, ảnh thu nhỏ render một lần, AI `doc_split` mặc định tắt, lô ≤ 30 trang / 15 MB chồng 1 trang, trần 20 MB / 100 trang.

# Task (sau Gate 1)
DB-01 model + migration + mã HSCT + loại tài liệu + kiểm phủ (thuần) + test · DB-02 PDF: đếm / render / tách (pypdfium2) + giới hạn + test ·
DB-03 AI doc_split (ai_platform, lô, ghép) + test với transport giả · DB-04 router + quyền + liên kết + checklist thanh toán + test ·
DB-05 giao diện (MENU, danh sách, chi tiết lưới trang + sửa đoạn, khối trên dự án / hợp đồng / thanh toán / Capex) · DB-06 tài liệu + CLAUDE.md.
Làm sau khi PR nhóm D (#268) và nhóm E merge; PR riêng.
