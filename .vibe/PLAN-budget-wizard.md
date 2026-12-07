# Mục tiêu
Mỗi dòng ngân sách (Opex / Capex) trở thành **một không gian làm việc có Wizard từng bước**. Mỗi bước hiện trạng thái, có nút
"Bước tiếp" dẫn tới việc cần làm, và lần sau mở lại biết ngay đang dừng ở đâu. Backend trả đủ tham chiếu chéo giữa các mục
(tờ trình, báo giá, dự án, kế hoạch năm sau, hợp đồng, đợt, hồ sơ chứng từ). Có lối nhập tay dữ liệu lịch sử cũ, không bị
ép đi tuần tự. Toàn bộ nằm trong một PR.

Nguồn: critique `.impeccable/critique/2026-12-07T08-15-47Z__frontend-js-views-spend-js.md` (23/40; P0 = 1, P1 = 2).

# Quyết định của chủ sản phẩm (07/12/2026)
- D1: Wizard nằm **trong chi tiết dòng ngân sách**. Menu Tài chính giữ nguyên; các menu Hợp đồng / Hồ sơ / Mua sắm chỉ còn
  để tra cứu chéo và làm theo lô.
- D2: **Không khoá bước.** Tờ trình và báo giá là bước tuỳ chọn: không có thì hiện "Tuỳ chọn" hoặc "Bỏ qua", không chặn bước sau.
- D3: Đợt đã trả mà thiếu chứng từ vẫn **tính là Hoàn tất**, nhưng bước Hồ sơ ghi rõ "thiếu N chứng từ". Người có quyền Duyệt
  được ghi nhận "đã trả trước khi dùng ICO" thẳng từ trạng thái chờ, có ngày trả, số UNC và nhật ký.

# Ràng buộc & quyết định kỹ thuật
- D4: Bước được **suy ra từ dữ liệu đã có**: không thêm cột trạng thái, không lưu nháp theo bước (mỗi bước đã ghi vào bản ghi
  thật của nó). Hàm thuần `spend/workflow.py::steps(kind, facts)` và loader theo lô `for_lines(db, opex_ids, capex_ids)`, số
  truy vấn cố định, không N+1. Đây là một nguồn duy nhất cho chi tiết, danh sách và Tổng quan.
- D5: Các bước.
  - **Opex**: Thông tin → Tờ trình (tuỳ chọn) → Hợp đồng → Đợt thanh toán → Thanh toán → Hồ sơ → Hoàn tất.
  - **Capex**: Thông tin → Báo giá (tuỳ chọn) → Tờ trình (tuỳ chọn) → Duyệt dự án → Hợp đồng → Đợt thanh toán → Thanh toán →
    Hồ sơ → Hoàn tất.
  - Trạng thái mỗi bước: `done | current | todo | optional | warn`.
    - `optional`: bước tuỳ chọn chưa làm.
    - `warn`: bước Hồ sơ còn thiếu chứng từ; vẫn coi là xong (D3).
  - `current` là bước **bắt buộc** đầu tiên chưa xong.
  - Tiêu chí xong:
    - Tờ trình: có tờ trình `approved`.
    - Báo giá: có gói báo giá đã chọn (`selected` / `closed`).
    - Duyệt dự án: Capex `status != draft`.
    - Hợp đồng: có ≥ 1 hợp đồng và mọi hợp đồng `signed`.
    - Đợt thanh toán: hợp đồng ≥ 1, `noSchedule = 0`, `scheduled > 0`.
    - Thanh toán: mọi đợt `paid`.
    - Hồ sơ: mọi đợt `paid` đủ checklist bắt buộc **hoặc** có hồ sơ chứng từ liên kết; ngược lại `warn` "thiếu N".
  - Opex `stopped` / `renewed` thì không có bước current; nhãn tổng lấy theo trạng thái của Opex.
- D6: `next = {label, action, code?}`. `action` thuộc `ct-new | ct-goto | cpx-approve | renew | none`. Ví dụ:
  - "Tạo hợp đồng";
  - "Tải bản ký HD-2026-0003";
  - "Khai đợt thanh toán · HD-…";
  - "Ghi nhận thanh toán đợt 2 · HD-…";
  - "Duyệt dự án";
  - "Gia hạn" (Opex đã xong và còn ≤ ngưỡng nhắc).
- D7: Tham chiếu chéo trong API chi tiết `GET /spend/opex/{code}` và `GET /spend/capex/{code}`, khối `refs`:
  - `proposals[{code, status, statusLabel}]` — Opex qua `proposal_opex`, Capex qua `proposals.capex_project_id`;
  - `quotes[{code, title, status}]` — Capex qua `quote_requests.capex_project_id`, Opex qua cột mới `quote_requests.opex_id`;
  - `projects[{code, name}]` — qua `renovation_projects.capex_project_id` (chỉ Capex);
  - `planLines[{fiscalYear, version, title, planStatus}]` — dòng `budget_plan_lines` có `applied_code = code`, hoặc
    (`kind` khớp và `source_id = id`);
  - danh sách hợp đồng giữ nguyên trong `contracts`.

  Danh sách Opex / Capex thêm `step: {key, label, index, total, next}` cho mỗi dòng, tính theo lô.
- D8: Cột mới duy nhất: `quote_requests.opex_id INTEGER REFERENCES opex_items(id) ON DELETE RESTRICT`, nullable, có index.
  - Đưa vào `additive`.
  - Tạo / sửa gói báo giá nhận `opexCode`. Một gói gắn **tối đa một** trong Capex / Opex / dự án? Không đổi luật cũ: Capex và dự
    án hiện có thể cùng tồn tại. Thêm luật ở service: `opex_id` và `capex_project_id` không cùng có giá trị.
- D9: Lối nhập dữ liệu cũ, đều không đổi schema:
  - (a) `POST …/payments/{id}/paid` nhận `{"legacy": true}` khi đợt đang `pending` (quyền approver). Không cần nộp checklist.
    Audit `spend.payment.paid_legacy`.
  - (b) `POST /spend/contracts/{code}/sign` nhận form `signedAt` (ngày, ≤ hôm nay, mặc định hôm nay) cho mọi trường hợp ký.
  - (c) `POST /spend/proposals/import` (multipart, quyền **approver**) gồm `kind`, `subject`, `opexCodes` | `capexCode`, file
    PDF, `approvedAt`. Kết quả: `status = approved`, `file_id` = PDF, `template_id` = mẫu đang dùng (hoặc mẫu bất kỳ) đúng loại;
    không có mẫu nào thì 409. Audit `spend.proposal.import`.
  - (d) Importer thêm loại `contract` (sheet "Hợp đồng & đợt"): mỗi dòng có Mã Opex / Capex, Tên hợp đồng, Đợt, Số tiền, Hạn,
    Ngày trả, Số tiền đã trả, Số UNC.
    - Dòng có cùng (mã dòng ngân sách, tên hợp đồng) gộp thành một hợp đồng.
    - Hợp đồng được tạo ở trạng thái `draft`, vì CHECK `ck_contract_signed` bắt buộc có bản ký PDF; bản ký tải sau qua lối
      ký thẳng.
    - Đợt có ngày trả thì ghi `paid`, cùng lối legacy.
    - Có xem trước / xác nhận như Opex / Capex, cùng khoá nhập `IMP-CT`.
- D10: Giao diện, tái dùng cái có sẵn:
  - `uiFlow(steps, {label})` trong `ui.js`: chuyển `.db-flow` thành `.ui-flow` dùng chung, sửa Hồ sơ chứng từ dùng lại.
  - Chi tiết Opex / Capex có thanh bước ở đầu, và nút chính duy nhất "Bước tiếp: …" ở `sp-pane-actions`. "Gia hạn" chỉ là nút
    chính khi đã xong.
  - Khối "Liên quan" gồm tờ trình, báo giá, dự án, kế hoạch năm sau; mã bấm được, đi qua `spOpenLink`.
  - `dbLinkedBlock('opex', id)` trên Opex. Nút "Tải hồ sơ cho mục này" gọi `dbOpenUpload({link})` để tự gắn sau khi tạo.
  - Khối "Nhập dữ liệu cũ" (`<details>`, editor / approver) có form gọn: tên hợp đồng, PDF ký + ngày ký, các đợt đã trả
    (số tiền, ngày, UNC), cùng nút "Nhập tờ trình đã duyệt (PDF)".
  - Hàng danh sách hiện "Bước n/N · <tên bước>".
  - Tổng quan có khối "Theo bước": đếm số dòng dừng ở mỗi bước; bấm vào thì mở danh sách Opex / Capex lọc theo bước. Dùng tham
    số `step` của API danh sách, lọc trong Python **sau** khi tính theo lô, giới hạn trang như cũ.
  - Ngân sách năm sau: `appliedCode`, `a.refs` và mã ở bảng "Phát sinh ngoài kế hoạch" bấm được.
- D11: Sửa lỗi đi kèm:
  - Deep link `?code=` mở nhầm dòng đầu (race). `spOpenDetail` dùng một token yêu cầu và bỏ kết quả cũ.
  - Kết luận "FY giảm 100%" khi chưa có kế hoạch: sửa thành "Chưa lập kế hoạch FY …".
  - Nút "Thêm khoản" bị cắt ở 390 px.
  - Hộp thoại hợp đồng mở trên Opex: bấm mã OPX / CPX trong hộp thoại thì đóng hộp thoại trước.

# Sau Gate 1 (xem .vibe/CHALLENGES-budget-wizard.md C-81..C-90, đều Accepted trừ phần cắt phạm vi)
- D5, D7, D9 bổ sung theo C-82..C-90. Schema thêm: `quote_requests.opex_id` + CHECK `ck_quote_one_budget`; `proposals.approved_at`, `approved_by`, `imported`.
- Gate 2 riêng sau BW-2 + BW-3.

# Ngoài phạm vi (Deferred, ghi vào PR)
- Gộp menu Tài chính (D1).
- Mở hợp đồng trong khung thay hộp thoại.
- Mục Inbox "dòng dừng ở bước quá N ngày".
- FK báo giá thắng ↔ hợp đồng.
- Gộp `opex_items.contract_ref` vào bảng hợp đồng.
- Gộp 3 kho file.
- N+1 của `dbHydrate`.

# Tiêu chí hoàn thành
- [ ] `tests/test_spend_workflow.py`: các ca bước có số cụ thể —
  - Opex mới;
  - có hợp đồng nháp;
  - đã ký chưa khai đợt;
  - một đợt chờ;
  - mọi đợt đã trả thiếu chứng từ (`warn`, vẫn `done`);
  - Capex nháp;
  - Capex có gói báo giá đã chọn;
  - tờ trình approved;
  - Opex stopped;
  - số truy vấn của `for_lines` không tăng theo số dòng.
- [ ] Test API:
  - `refs` đủ 4 loại;
  - `paid` legacy (editor 403, approver 200, đợt submitted vẫn đi được như cũ);
  - `signedAt`;
  - `proposals/import` (viewer / editor 403, file không PDF 415, approved);
  - `quote opexCode` cùng luật không đồng thời Capex;
  - importer `contract` (xem trước + xác nhận, gộp hợp đồng, đợt đã trả);
  - danh sách có `step`, lọc `step=`.
- [ ] `python -m pytest tests -q -m "not slow"` pass. Chạy `pyflakes` trên các file .py đã sửa.
- [ ] Demo ở 1440 + 390 px:
  - Wizard hiện đúng bước cho dữ liệu seed;
  - "Bước tiếp" mở đúng chỗ;
  - nhập dữ liệu cũ chạy được đầu → cuối;
  - không cuộn ngang;
  - `ui_audit.js` không có lỗi mới.
- [ ] Docs `docs/huong-dan-chi-tiet.md`.
- [ ] `/simplify`, Gate 2, `/security-review`.

# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| BW-1 | Backend: `spend/workflow.py` (`steps` thuần + `for_lines` + `refs`), nối vào API chi tiết / danh sách Opex & Capex + lọc `step`, test | — | Cao | todo |
| BW-2 | Backend lối dữ liệu cũ: `paid` legacy, `signedAt`, `proposals/import`, `quote_requests.opex_id` (schema) + `opexCode`, test | — | Cao | todo |
| BW-3 | Backend importer loại `contract` + router + test | BW-2 | TB | todo |
| BW-4 | Frontend: `uiFlow` dùng chung, Wizard + "Bước tiếp" + "Liên quan" + hồ sơ tại chỗ trên Opex & Capex, hàng danh sách, sửa deep link / hộp thoại | BW-1 | TB | todo |
| BW-5 | Frontend: khối "Nhập dữ liệu cũ", nhập tờ trình PDF, chọn Opex ở gói báo giá, nhập Excel hợp đồng, Tổng quan "Theo bước" + câu FY, mã bấm được ở Ngân sách năm sau, 390 px | BW-2, BW-3, BW-4 | TB | todo |
| BW-6 | Docs + `/simplify` + Gate 2 + `/security-review` | tất cả | — | todo |
