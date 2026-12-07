# BW-3: Nhập Excel "Hợp đồng & đợt" (dữ liệu cũ)

## Mục tiêu
Thêm loại nhập `contract` vào importer: từ một file Excel, tạo hợp đồng cho các khoản Opex / Capex đã có, kèm đợt thanh
toán; đợt có ngày trả được ghi nhận "đã trả" theo lối dữ liệu cũ. Cách làm giống Opex / Capex: xem trước, rồi xác nhận.

## Bối cảnh cần biết
- PLAN `.vibe/PLAN-budget-wizard.md` D9(d). Challenge bắt buộc theo: `.vibe/CHALLENGES-budget-wizard.md` C-81 (quyền approver +
  audit từng đợt), C-87 (đợt nhập không có checklist), C-88 (chống nhập trùng).
- BW-2 đã tạo hàm service ghi đợt đã trả kiểu dữ liệu cũ. Tìm `mark_paid_legacy` (`grep -rn mark_paid_legacy backend/app`) và
  **dùng lại hàm đó** cho mỗi đợt có ngày trả, để audit `spend.payment.paid_legacy` ghi theo từng đợt. Không viết logic paid
  riêng.
- CHECK `ck_contract_signed` buộc hợp đồng `signed` phải có file. Vì vậy hợp đồng nhập ở trạng thái **`draft`**,
  `current_version_no = 0`; bản ký PDF tải sau bằng lối ký thẳng.
- Quy tắc CLAUDE.md:
  - 12: dùng helper sẵn có của importer (`_find_header`, `_date`, `_money`, `_text`, `_Refs` nếu phù hợp, `norm_text` của
    `shared/text.py`, `codes.next_code`, `service.audit`);
  - 11: test có số liệu;
  - 5: thông báo tiếng Việt.
- Skill: `spend-module`.

## Phạm vi
- Được sửa: `backend/app/spend/importer.py`, `backend/app/routers/spend_import.py`, test mới
  `backend/tests/test_spend_import_contracts.py`.
- KHÔNG sửa: models / schema, frontend, các router khác.

## Yêu cầu chi tiết

### 1. Cột của sheet
`CONTRACT_COLUMNS`: tên đầu tiên là tiêu đề trong file mẫu, các tên sau là alias.

| Khoá | Tiêu đề / alias | Bắt buộc |
|---|---|---|
| `line` | "Mã Opex / Capex" (ma opex, ma capex, ma dong ngan sach, opex, capex, budget code) | có |
| `title` | "Tên hợp đồng" (ten hop dong, hop dong, contract) | có |
| `vendor` | "Nhà cung cấp" | không; thiếu thì dùng NCC của khoản Opex, gặp NCC chưa có thì tạo qua cơ chế sẵn có của importer |
| `seq` | "Đợt" (dot, dot thanh toan, installment) | không; tên / số đợt |
| `amount` | "Số tiền đợt" (so tien, so tien dot, amount) | có |
| `dueDate` | "Hạn thanh toán" | không |
| `paidAt` | "Ngày trả" (ngay tra, ngay thanh toan, paid date) | không |
| `paidAmount` | "Số tiền đã trả" | không |
| `paymentRef` | "Số UNC" (unc, so chung tu, payment ref) | không |
| `note` | "Ghi chú" | không |

`REQUIRED["contract"] = ("line", "title", "amount")`. `_sheet` nhận thêm `kind == "contract"`.

### 2. Xem trước `_contract_rows`
- Gộp các dòng có cùng `(mã dòng ngân sách, norm_text(title))` thành **một hợp đồng**. Đợt đánh số theo thứ tự dòng (seq 1..n);
  tiêu đề đợt lấy cột "Đợt", trống thì "Đợt {n}".
- Mỗi hợp đồng là một `action`:
  - `error`: mã không tồn tại (OPX- / CPX-), số tiền không hợp lệ, ngày trả trong tương lai, số tiền đã trả âm.
  - `skip` (C-88): dòng ngân sách đã có hợp đồng cùng tên (so bằng `norm_text`); lý do "Đã có hợp đồng {code} cùng tên".
  - `create`: các trường hợp còn lại.
- Trả `{"sheet", "contracts": [{row, line, title, vendor, action, reason, payments: [{seq, title, amount, dueDate, paidAt,
  paidAmount, paymentRef}]}], "summary": {total, create, skip, error, payments, paid, amountPaid}}`.
- `public_preview` dùng chung cách làm sạch.

### 3. Xác nhận `_contract_commit`
- Mỗi hợp đồng `create`:
  - `Contract(status="draft", current_version_no=0, opex_id | capex_project_id, vendor_id, title, note="Nhập từ Excel (dữ liệu cũ).", created_by)`;
  - mã sinh bằng `codes.next_code(db, "contract", <năm tài chính của dòng>)`.
- Mỗi đợt tạo `ContractPayment(seq, title, amount, due_date, status="pending")`. **Không** chép checklist mặc định (C-87).
- Đợt có `paidAt` thì gọi `mark_paid_legacy` với paidAt, paidAmount (thiếu = amount), paymentRef.
- `IMPORT_LOCK_KEYS["contract"] = "IMP-CT"`.
- Audit tổng `spend.import.contract` như các loại khác.

### 4. Router
- `KIND` cho phép `contract`.
- Với `kind == "contract"`: preview **và** commit yêu cầu quyền **approver** (C-81). Kiểm bằng `has_role(user, "approver")` /
  `require_spend` hiện có; thiếu quyền trả 403 "Nhập hợp đồng & đợt cần quyền Duyệt." Opex / Capex giữ quyền editor.
- `template.xlsx?kind=contract`:
  - sheet "Hợp đồng & đợt", 2–3 dòng ví dụ (một hợp đồng 2 đợt, một đợt đã trả);
  - định dạng ngày và số giống các loại khác;
  - sheet "Hướng dẫn" ghi các quy tắc:
    - mỗi dòng là một đợt; các dòng cùng Mã + Tên hợp đồng gộp thành một hợp đồng;
    - hợp đồng được tạo ở trạng thái Nháp, tải bản ký PDF sau trên trang hợp đồng;
    - đợt có Ngày trả được ghi là đã trả (quyền Duyệt);
    - hợp đồng trùng tên trong cùng dòng ngân sách bị bỏ qua.
- Cập nhật docstring đầu file.

## Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests/test_spend_import_contracts.py -q` pass. Các ca:
  - File 4 dòng: OPX A gồm hợp đồng "HĐ bảo hành" 2 đợt (đợt 1 trả 15/03/2024, 300.000.000, UNC "UNC-01"; đợt 2 chưa trả);
    CPX B gồm 1 hợp đồng 1 đợt; một dòng mã không tồn tại.
  - Preview: create 2, error 1, payments 3, paid 1, amountPaid 300.000.000.
  - Commit với `skipErrors`:
    - 2 hợp đồng `draft`;
    - 3 đợt, 1 đợt `paid` với `paid_at` 2024-03-15, `submitted_at` NULL, không có `PaymentDocument`;
    - có 1 audit `spend.payment.paid_legacy`.
  - Nhập lại cùng file: 0 create, 2 skip.
  - Editor bị 403 ở cả preview và commit; editor vẫn nhập Opex được như cũ.
  - Ngày trả trong tương lai → dòng error.
  - `template.xlsx?kind=contract` trả file .xlsx có tiêu đề đúng.
- [ ] `cd backend && timeout 1500 python -m pytest tests -q -m "not slow" -p no:warnings` pass.
- [ ] `python -m pyflakes` các file đã sửa.

## Ghi chú
- Xem `backend/tests/test_spend_import*.py` để biết cách dựng file .xlsx trong test.
- Không commit.
