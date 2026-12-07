# BW-2: Backend, lối nhập dữ liệu cũ và liên kết báo giá ↔ Opex

## Mục tiêu
Cho phép nhập tay dữ liệu lịch sử mà không phải đi tuần tự từng bước:
- ghi nhận đợt đã trả thẳng từ trạng thái chờ;
- ghi ngày ký của bản ký PDF;
- nhập tờ trình đã duyệt từ file PDF.

Ngoài ra, gói báo giá được gắn với một khoản Opex (cột mới).

## Bối cảnh cần biết
- Kế hoạch: `.vibe/PLAN-budget-wizard.md` (D3, D8, D9). Challenge đã chốt: `.vibe/CHALLENGES-budget-wizard.md`, các mục C-86,
  C-87, C-89, C-90 thuộc task này.
- Quy tắc CLAUDE.md áp dụng:
  - 4 (schema): cột mới đặt trong `additive` của `database.py::ensure_schema()`, nullable hoặc có DEFAULT. CHECK mới khai trên
    model (`ensure_schema` tự thêm `NOT VALID` rồi `VALIDATE`).
  - 5: thông báo lỗi bằng tiếng Việt có dấu; code và comment bằng tiếng Anh.
  - 7: endpoint chọn rõ quyền.
  - 11: test có số liệu cụ thể.
  - 12: dùng helper sẵn có (`service._date`, `service._money`, `service._text`, `service.audit`, `files.read_upload` / `files.store`
    / `files.finalize` / `files.discard`, `fiscal.today_vn`).
- Skill: `spend-module` (tiền VND số nguyên, phân quyền 4 mức, upload an toàn).

## Phạm vi
- Được sửa:
  - `backend/app/spend/models.py`
  - `backend/app/database.py`
  - `backend/app/routers/spend_payments.py`
  - `backend/app/routers/spend_contracts.py`
  - `backend/app/routers/spend_proposals.py`
  - `backend/app/routers/spend_quotes.py`
  - `backend/app/routers/spend.py`: **chỉ** hàm `delete_opex`.
  - Test mới `backend/tests/test_spend_legacy.py`.
  - Có thể thêm hàm vào một module service nếu cần dùng chung với importer, ví dụ `backend/app/spend/payments.py` mới, chứa
    `mark_paid_legacy(db, user, request, contract, payment, paid_at, paid_amount, payment_ref)`. **BW-3 sẽ gọi lại hàm này.**
- KHÔNG được sửa: frontend, `spend/importer.py`, `spend/execution.py`, các phần khác của `routers/spend.py` / `spend_capex.py`.

## Yêu cầu chi tiết

### 1. Đợt đã trả nhập từ dữ liệu cũ
Endpoint `POST /api/spend/contracts/{code}/payments/{id}/paid`, file `spend_payments.py::mark_paid`.
- Body có `"legacy": true` và đợt đang `pending`: cho phép, quyền approver như hiện tại.
- `paidAt` **bắt buộc** và không được sau `fiscal.today_vn()`. Thiếu thì 400; ngày trong tương lai thì 400.
- Không cần nộp hồ sơ, không đổi checklist. Giữ `submitted_at` / `submitted_by` là NULL.
- Audit `spend.payment.paid_legacy` gồm code, seq, paidAt, paidAmount, paymentRef.
- Đặt logic trong hàm service `mark_paid_legacy` để BW-3 dùng lại.
- Không có `legacy`: hành vi giữ nguyên. Đợt `pending` vẫn trả 409, đúng thông báo cũ.
- `undo_paid` (unpay): nếu `submitted_at IS NULL` thì đưa về `pending`; ngược lại về `submitted` như cũ.

### 2. Ngày ký của bản ký PDF
Endpoint `POST /api/spend/contracts/{code}/sign`, file `spend_contracts.py::sign`.
- Thêm `signedAt: Optional[str] = Form(default=None)`, dạng ngày ISO. Ngày phải ≤ hôm nay theo giờ VN; mặc định là bây giờ.
- Lưu `signed_at` = ngày đó lúc 12:00 giờ VN, tức 05:00 UTC: `datetime.combine(d, time(5, 0))`.
- Audit `spend.contract.sign` ghi thêm `signedAt` (ISO date) khi có gửi.
- Giữ nguyên UPDATE có điều kiện và luật trạng thái hiện có.

### 3. Thông tin duyệt và nhập tờ trình đã duyệt
Model `Proposal` thêm 3 cột nullable:
- `approved_at DateTime`
- `approved_by String(255)`
- `imported Boolean`, mặc định False (`server_default` false). Trong `additive` dùng kiểu `BOOLEAN DEFAULT FALSE`; xem cách các
  cột Boolean khác khai trong `additive` để chạy được cả SQLite lẫn PostgreSQL.

Chuyển trạng thái `approve` (`change_status`) ghi luôn `approved_at = utcnow`, `approved_by = user`, đi trong cùng
`_set_if_status`.

Endpoint mới `POST /api/spend/proposals/import`:
- Multipart, `require_spend("approver")`. **Đăng ký trước** route `/{code}` nếu có xung đột thứ tự route.
- Trường form:
  - `kind` (A / B)
  - `subject`
  - `opexCodes`: CSV, tuỳ chọn
  - `capexCode`: tuỳ chọn
  - `approvedAt`: ngày, bắt buộc, ≤ hôm nay
  - `department`: tuỳ chọn
  - `file`: PDF, chỉ nhận PDF qua `files.store(..., allowed=(files.PDF,))`, sai loại trả 415 như chỗ khác
- Liên kết kiểm bằng `_links` sẵn có (không truyền quote).
- `template_id`: lấy mẫu `active` đúng kind có id nhỏ nhất; không có thì lấy mẫu bất kỳ đúng kind. Không có mẫu nào thì 409
  "Chưa có mẫu tờ trình loại {kind} — thêm ở Cài đặt → Chi phí & nhắc hạn → Mẫu tờ trình trước khi nhập."
- Tạo bản ghi với `status = "approved"`, `imported = True`, `file_id = row.id`, `approved_at` = ngày đó lúc 05:00 UTC,
  `approved_by = user`, `code = codes.next_code(...)` giống `create_proposal`, cùng các dòng `ProposalOpex`.
- Audit `spend.proposal.import`.
- Bọc file theo đúng mẫu try / finalize / discard như `sign`.
- `_detail` trả thêm `approvedAt`, `approvedBy`, `imported`.

### 4. Gói báo giá gắn với Opex
Model `QuoteRequest` thêm:
- `opex_id = Column(Integer, ForeignKey("opex_items.id", ondelete="RESTRICT"), nullable=True, index=True)`
- `additive`: `("opex_id", "INTEGER REFERENCES opex_items(id) ON DELETE RESTRICT")`
- CHECK `ck_quote_one_budget`: `opex_id IS NULL OR capex_project_id IS NULL`

`_apply_request`:
- `opexCode` chỉ được xử lý khi **khoá có trong body** (`"opexCode" in data`); rỗng nghĩa là bỏ liên kết.
- **Đổi luôn `capexCode` sang cùng kiểu** (chỉ đổi khi khoá có mặt), để PUT cũ không có khoá không xoá liên kết. Kiểm lại test
  cũ của báo giá: nếu có test dựa vào việc bỏ khoá để xoá liên kết thì giữ nguyên hành vi cho `capexCode` và báo lại.
- Gắn cả hai cùng lúc → 400 "Gói báo giá gắn với một dự án Capex hoặc một khoản Opex, không cả hai."
- `_detail` của gói trả `opexCode`.

Các chỗ khác cần chạm:
- `create_capex_from_quote`: gói đã gắn Opex → 409 "Gói đã gắn khoản Opex {code}."
- `create_contract_from_quote`: gói gắn Opex thì hợp đồng gắn `opex_id`, dùng năm của Opex để sinh mã; có cùng kiểm "đã có
  hợp đồng với NCC này". Không có cả Capex lẫn Opex → thông báo "Gắn dự án Capex hoặc khoản Opex cho gói trước."
- `spend_proposals._links`: gói có `opex_id`, không truyền `opexCodes` / `capexCode` thì kế thừa khoản Opex đó.
- `routers/spend.py::delete_opex`: đã có gói báo giá gắn vào → 409 "Khoản đã có gói báo giá gắn vào — không xoá được, hãy
  chuyển sang Ngừng."

## Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests/test_spend_legacy.py -q` pass, các test đều có số cụ thể:
  - `legacy paid`:
    - editor nhận 403;
    - thiếu `paidAt` nhận 400; ngày tương lai nhận 400;
    - approver làm đúng thì nhận 200, status `paid`, `paid_amount`, `submitted_at` vẫn NULL;
    - unpay (admin) đưa về `pending`;
    - đợt `pending` không có legacy vẫn trả 409.
  - `sign` với `signedAt=2024-03-15`: `signedAt` trả về bắt đầu bằng `2024-03-15`; ngày tương lai nhận 400.
  - Duyệt tờ trình bình thường ghi `approvedAt`.
  - `import`:
    - viewer / editor nhận 403;
    - file .docx nhận 415;
    - không có mẫu nhận 409;
    - làm đúng: `approved`, `imported`, liên kết Opex, file tải về được.
  - Báo giá:
    - `opexCode` và `capexCode` cùng lúc nhận 400;
    - PUT không có khoá giữ nguyên liên kết;
    - `to_capex` của gói đã gắn Opex nhận 409;
    - `to_contract` của gói Opex tạo hợp đồng gắn Opex;
    - `delete_opex` nhận 409 khi khoản đã có gói báo giá.
- [ ] `cd backend && timeout 1500 python -m pytest tests -q -m "not slow" -p no:warnings` pass (toàn bộ).
- [ ] `python -m pyflakes` trên mọi file .py đã sửa không báo import thừa mới.

## Ghi chú / bẫy đã biết
- Fixture: xem `backend/tests/test_spend_contracts.py` (`_login`, `_opex`, `admin`, `app_`, `editor`; user `approver1`) và test
  của tờ trình / báo giá có sẵn (`grep -l proposals backend/tests`) để tạo mẫu tờ trình.
- PDF giả trong test: `b"%PDF-1.7 ..."` được chấp nhận (xem `test_spend_contracts.py`).
- Không in mật khẩu, token. Không commit.
