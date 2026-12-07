# BW-5: Frontend nhập dữ liệu cũ, Tổng quan theo bước, mã bấm được

## Mục tiêu
Người dùng nhập được dữ liệu lịch sử ngay trong giao diện, không phải gọi API tay:
- đợt đã trả trước đây;
- hợp đồng cũ kèm bản ký và ngày ký;
- tờ trình đã duyệt dạng PDF;
- gói báo giá gắn vào khoản Opex;
- Excel hợp đồng và đợt thanh toán.

Ngoài ra Tổng quan có khối "Theo bước", và mã ở Ngân sách năm sau bấm được.

## Bối cảnh cần biết
- PLAN `.vibe/PLAN-budget-wizard.md` (D9, D10); CHALLENGES C-86..C-103.
- BW-4 đã làm Wizard. Helper sẵn có trong `spend.js`: `spFlowHtml`, `spNext`, `spRefsHtml`, `spHandleRef`, `spRunNext`, `spOpenLink`.
- Backend đã có, đọc router để đúng body / trường form:
  - **Đợt đã trả trước đây:** `POST /api/spend/contracts/{code}/payments/{id}/paid` với `{legacy:true, paidAt, paidAmount?, paymentRef?}`.
    - Quyền approver, đợt phải ở `pending`.
    - `paidAt` phải từ năm 2000 và trước ngày tạo đợt. Lỗi 400 trả câu tiếng Việt; hiển thị nguyên câu đó.
  - **Ngày ký:** `POST /api/spend/contracts/{code}/sign` multipart `file` + `signedAt` (YYYY-MM-DD), quyền approver.
  - **Tờ trình đã duyệt:** `POST /api/spend/proposals/import` multipart, quyền approver: `file` (PDF), `kind`, `subject`, `approvedAt`, `opexCodes?` (CSV), `capexCode?`, `quoteCode?`. Đọc `routers/spend_proposals.py::import_proposal` để đúng tên trường.
    - Admin xoá được tờ trình `imported`.
  - **Gói báo giá:** body có `opexCode`; `""` để bỏ liên kết. Gửi cả `capexCode` và `opexCode` có giá trị → 400.
  - **Importer:** `kind=contract` cho `/api/spend/import/preview|commit` và `template.xlsx?kind=contract`, quyền approver.
    - Preview có `summary` gồm `payments`, `paid`, `amountPaid` và `headers` (tiêu đề gốc của file). BW-3b đang thêm `headers`; nếu chưa có thì bỏ qua.
  - **Danh sách theo bước:** `GET /api/spend/workflow/summary?fy=` → `{opex:[{key,label,count}], capex:[…]}`. Danh sách Opex / Capex nhận `step=<key>`.
- Quy tắc CLAUDE.md:
  - 5, 6: MASTER §6 form / nhãn, `uiDropzone` để chọn file, ô ngày `input[data-date]` (không `type=date`).
  - 7: escape mọi chuỗi từ Excel / người dùng (`reason`, `title`, `vendorName`, `headers`).
  - 12.
- Skill: `web-layout`, `spend-module`.

## Phạm vi
- Được sửa:
  - `frontend/js/views/spend.js`
  - `spend_capex.js`
  - `spend_payment.js`
  - `spend_contract.js`
  - `spend_proposal.js`
  - `spend_quote.js`
  - `spend_import.js`
  - `spend_report.js`
  - `spend_plan.js`
  - `frontend/css/modules.css` (cuối file)
- KHÔNG sửa: backend (agent khác đang sửa `workflow.py` / `importer.py`), `ui.js` trừ khi thật cần.

## Yêu cầu
1. **Đợt đã trả trước đây** (`spend_payment.js`)
   - Trên đợt `pending`, người có quyền approver thấy thêm nút phụ "Đã trả trước đây".
   - Bấm mở form nhỏ: ngày trả (bắt buộc), số tiền đã trả (mặc định bằng số tiền đợt), số UNC.
   - Gửi `legacy:true`, xong thì tải lại.
   - Đợt `paid` có `submittedAt` rỗng: thêm `uiTag('Nhập dữ liệu cũ')`. Nếu checklist còn thiếu thì ghi chú "Bổ sung chứng từ qua Hồ sơ chứng từ" (C-95).
2. **Hợp đồng chưa có phiên bản** (`spend_contract.js`)
   - Form tải bản ký trực tiếp (đã có từ PR #295) thêm ô "Ngày ký", gửi `signedAt`.
3. **Khối "Nhập dữ liệu cũ" trên chi tiết Opex** (`spend.js`, `<details class="sp-legacy">`)
   - Chỉ hiện với approver, khi dòng chưa có hợp đồng nào, hoặc có hợp đồng mà còn đợt `pending`.
   - Đặt sau "Liên quan", trước "Hồ sơ chứng từ".
   - Form gồm:
     - tên hợp đồng (mặc định "Hợp đồng <tên dòng>");
     - PDF đã ký (`uiDropzone`) và ngày ký;
     - danh sách đợt đã trả: thêm / xoá dòng, mỗi dòng có số tiền, ngày trả, số UNC.
   - Nút chính "Lưu dữ liệu cũ" làm tuần tự:
     1. `POST /api/spend/contracts` `{title, opexCode}`;
     2. `/sign` với file + `signedAt`, nếu có file;
     3. với mỗi đợt: tạo đợt (đọc endpoint tạo đợt ở `spend_payment.js`), rồi `/paid` với `legacy:true`.
   - Lỗi giữa chừng: dừng, báo rõ đã tạo đến đâu kèm mã hợp đồng, và mở hợp đồng để làm tiếp. Không tự xoá.
   - Kèm nút phụ "Nhập tờ trình đã duyệt (PDF)", gọi mục 4 với `opexCodes` điền sẵn.
   - Chi tiết Capex: chỉ thêm nút "Nhập tờ trình đã duyệt (PDF)" với `capexCode`.
4. **Nhập tờ trình đã duyệt** (`spend_proposal.js`)
   - Hàm `ppOpenImport(prefill)` mở hộp thoại: file PDF, loại (A/B hoặc các loại mẫu sẵn có — đọc `kind` hợp lệ trong backend), về việc, ngày duyệt, mã Opex / Capex điền sẵn.
   - Danh sách tờ trình có nút phụ "Nhập tờ trình đã duyệt" cho approver.
   - Chi tiết tờ trình `imported`:
     - hiện `uiTag('Nhập từ PDF')`;
     - admin có nút Xoá; nếu nút Xoá đang bị ẩn khi `approved` thì cho hiện khi `imported`.
   - Hiện `approvedAt` / `approvedBy` nếu có.
5. **Gói báo giá** (`spend_quote.js`)
   - Form có ô "Khoản Opex" cạnh "Dự án Capex" (datalist mã Opex, giống `qtCapexList`).
   - Ghi chú: chỉ gắn một trong hai.
   - Chi tiết hiện `opexCode` bấm được.
6. **Nhập Excel hợp đồng** (`spend_import.js` + nút)
   - `spImpOpen('contract')`: nhãn "Hợp đồng & đợt".
   - Preview hiện số hợp đồng tạo / bỏ qua / lỗi, số đợt, số đợt đã trả, tổng đã trả.
   - Có `headers` thì hiện bảng nhỏ "Cột trong file → hiểu là".
   - Nút mở: trong danh sách hợp đồng (`spend_contract.js`, chỗ có nút tạo hợp đồng) và trong khối "Nhập dữ liệu cũ" (mục 3), cho approver.
7. **Tổng quan** (`spend_report.js`)
   - Khối "Theo bước" (panel nhỏ, hai cột Opex / Capex): mỗi bước kèm số dòng.
   - Bấm vào bước → điều hướng `#/budget/opex` (hoặc `capex`) với lọc `step`. Cần thêm `step` vào bộ lọc `spState.filter` / tham số list; xem `spLoadList`. Khi đang lọc theo bước thì hiện chip "Bước: … ✕" để bỏ lọc.
   - Tham số `fy` lấy từ bộ lọc năm hiện có nếu có một năm, còn không thì bỏ.
   - KPI "So với năm nay": khi năm sau tổng = 0 thì ghi "Chưa có dữ liệu" thay cho "−100%".
8. **Ngân sách năm sau** (`spend_plan.js`)
   - `appliedCode`, các mã trong `a.refs` và mã ở bảng "Phát sinh ngoài kế hoạch" là nút `sp-link`, đi qua `spOpenLink` (OPX / CPX / HD…).
9. **390 px**: chạy `ui_audit` trên `budget/opex`, `budget/capex`, `budget`, `budget/plan`, `spend-contracts` ở 1440 và 390. Sửa cắt chữ / cuộn ngang.

## Tiêu chí hoàn thành
- [ ] `node --check` mọi file JS đã sửa.
- [ ] `cd backend && python -m pytest tests/test_report_center.py tests/test_frontend_markup.py -q` pass.
- [ ] Chạy demo (web-layout `run_demo.sh`; seed `$S/seed_budget.js`; `S` như BW-4; mật khẩu chỉ đọc từ file, không in).
  - [ ] Làm thật luồng mục 3 trên một Opex chưa có hợp đồng: tạo hợp đồng kèm PDF ký ngày 15/03/2024 và 2 đợt đã trả năm 2024. Sau đó thanh bước hiện hợp đồng / đợt / thanh toán là done, hồ sơ là warn.
  - [ ] Nhập một tờ trình PDF.
  - [ ] Bấm một bước ở Tổng quan → danh sách lọc đúng.
  - [ ] Chụp `$S/bw5-*.png` ở 1440 / 390; `ui_audit` không lỗi mới.
- [ ] Hook Impeccable sạch.
- Không commit. Báo cáo: file sửa, ảnh, audit, sai lệch.
