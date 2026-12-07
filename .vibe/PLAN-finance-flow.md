# Mục tiêu
Một khoản chi (Opex / Capex) đi trọn chuỗi tờ trình → hợp đồng → đợt thanh toán → chứng từ với ít thao tác nhất:
mỗi màn hình nói đúng bước kế và có nút làm bước đó, dữ liệu mang sang bước sau, chứng từ đã tách gắn một lần cho cả đợt.
Nguồn: `/impeccable critique` Tài chính 07/12/2026 (22/40, `.impeccable/critique/2026-12-07T10-44-09Z__frontend-js-views-spend-js.md`).
Chủ sản phẩm chọn: tự động hoá chuỗi trước; phạm vi P0 + P1 + P2; thêm *Không gian theo khoản chi* và *Bước tuỳ chọn theo ngưỡng tiền*.

# Ngoài phạm vi
- **Giải pháp & báo giá (gói báo giá)**: không thêm liên kết / nút mới (chủ sản phẩm dùng riêng). Chỉ đọc mã gói báo giá đã có của khoản chi.
- Sao chép file tờ trình / báo giá thành bản mới trong Hồ sơ chứng từ (dùng liên kết tới file sẵn có thay vì nhân bản).
- Kế hoạch năm sau, Cải tạo, Nhập Excel: không đổi.

# Ràng buộc & quyết định
- D1 — **Giá trị hợp đồng**: cột mới `contracts.value_amount` BigInteger nullable (VND sau VAT, quy tắc 4 `additive`). Tạo hợp đồng điền sẵn:
  Opex → `amount_gross` của khoản Opex; từ tờ trình có gói báo giá đã chọn → tổng (sau VAT) báo giá được chọn; Capex không có → để trống.
  Sửa được ở form hợp đồng. So sánh: tổng các đợt ≠ giá trị → THEO DÕI; giá trị > ngân sách của dòng → CẢNH BÁO.
- D2 — **Bước của một hợp đồng** là hàm thuần `workflow.contract_step(c)` trả `{key, label, next}`
  (nháp chưa có bản → tải v1; nháp có bản → chuyển đàm phán; đàm phán → chốt Final; final → tải bản ký; đã ký chưa có đợt → khai đợt;
  có đợt chưa trả hết → đợt kế; xong). Dùng cho: nút chính trên khung hợp đồng, `step` trong danh sách, kết luận `ctVerdict`
  (đếm theo bước, không còn “AN TOÀN” khi còn hợp đồng nháp / đã ký chưa có đợt).
- D3 — Khung hợp đồng hiện thanh bước của khoản chi cha (`workflow.for_lines` một dòng) + khối **Liên quan**: dòng cha, tờ trình
  (`ProposalContract`), mã gói báo giá của dòng cha (chỉ hiển thị), hồ sơ chứng từ (`dbLinkedBlock` sẵn có).
- D4 — **Lịch đợt theo mẫu**: `POST /spend/contracts/{code}/payments/plan` (editor), chỉ khi hợp đồng chưa có đợt và có giá trị:
  `full` (1 đợt 100 %), `split` (danh sách % cộng = 100, vd 30 / 70), `cycle` (Opex: chia theo kỳ `billing_cycle` từ `start_date` tới `end_date`,
  hạn = đầu mỗi kỳ). Làm tròn VND: các đợt đầu làm tròn xuống, đợt cuối nhận phần dư (tổng = giá trị). Checklist mặc định như tạo đợt tay.
- D5 — **Gắn chứng từ hàng loạt**: `attach-to-payment` nhận thêm `{pairs: [{itemId, documentId}, …]}` (≤ 50), cùng luật từng dòng,
  một commit; trả số đã gắn + lỗi từng cặp. Giao diện checklist đợt: nút “Gắn N tài liệu khớp loại” từ `payment-suggest` (chỉ dòng chưa có file),
  một hộp xác nhận liệt kê cặp. Hồ sơ đã tách và có liên kết hợp đồng / Opex: khối gợi ý “Đợt đang chờ chứng từ” với cùng nút.
  `workflow._next` bước `docs`: “Bổ sung chứng từ đợt N · HĐ” → mở hợp đồng.
- D6 — **Liên kết hai chiều**: tờ trình (đã duyệt, có dòng Opex / Capex) có nút “Tạo hợp đồng” → tạo hợp đồng gắn dòng đó, ghi `ProposalContract`,
  điền nhà cung cấp + giá trị (D1). Mọi mã chứng từ (Opex / Capex / HĐ / tờ trình / hồ sơ) hiển thị bằng một helper link `spCodeLink(kind, code)`
  dùng chung, thay `<b>` / `uiTag` rời rạc. Điều hướng bằng helper có chờ render, bỏ `location.hash = …; setTimeout(…, 400)`.
- D7 — **Bước tuỳ chọn theo ngưỡng tiền**: `SpendSettings.proposal_required_from`, `quote_required_from` (VND, 0 = tắt = như hiện nay).
  `workflow.steps`: ngân sách dòng ≥ ngưỡng → bước đó bắt buộc (chặn bước sau, hiện là bước hiện tại). Sửa ở Chi phí → Quản trị (admin).
- D8 — **Hồ sơ khoản chi** (không gian theo khoản chi): trang `#/budget/item?k=opex|capex&c=<mã>`; backend `GET /api/spend/workspace/{kind}/{code}`
  (viewer) là một nguồn số: thông tin dòng + `workflow` + tờ trình + mã gói báo giá + hợp đồng (giá trị, bước D2) + đợt (trạng thái, chứng từ thiếu)
  + hồ sơ chứng từ liên kết. Mỗi khối có trạng thái và đúng một nút chính (mở khung / hộp thoại sẵn có). Khung Opex / Capex có nút “Mở hồ sơ khoản chi”.
  Số lượng truy vấn cố định (không N+1).
- D9 — P2: ẩn ô `contractRef` khỏi form Opex (giữ cột; giá trị cũ hiện chỉ đọc nếu có), thanh công cụ Opex 390 px không cắt nút, chip lọc xếp ngang
  cuộn được, chiều cao ô nhập / nút cùng hàng bằng nhau (cuối `modules.css`), tiêu đề hộp thoại không nhảy cấp h2 → h4.
- Quy tắc áp dụng: 4 (schema), 5, 6, 7 (endpoint mới chọn quyền Chi phí rõ), 9 (không có danh sách VM), 10 (không có file xuất mới),
  11 (test số liệu cho lịch đợt / ngưỡng / bước hợp đồng), 12, 13 (gọi qua `api.*`, chạy `gen_api_client.py`).

# Tiêu chí hoàn thành (kiểm chứng được)
- [ ] (Chủ sản phẩm, 07/12) `/impeccable critique` Tài chính lần tới ≥ **36/40** (lần trước 25: Nielsen 3,3,3,2,2,2,3,2,2,3) → cần ~6 tiêu chí mức 4, còn lại mức 3; khoảng trống theo tiêu chí ở `.vibe/GAP-36.md`. Mục tiêu vươn tới (chủ sản phẩm, 07/12): **40/40**, mọi tiêu chí mức 4, phần từ 36 lên 40 ở `.vibe/GAP-40.md`.
- [ ] `pytest tests -q -m "not slow"` pass; test mới: `contract_step` mọi trạng thái; ngưỡng D7 (ngân sách 99 / 100 / 101 triệu với ngưỡng 100 triệu);
  lịch đợt `split` 30/70 của 100.000.001 đ (30.000.000 + 70.000.001), `cycle` quý cho 12 tháng (4 đợt, hạn đúng); bulk attach 2 cặp ok + 1 cặp sai;
  workspace: số truy vấn cố định khi 1 và 5 hợp đồng.
- [ ] `ctVerdict` trên demo có hợp đồng nháp → không còn “AN TOÀN”.
- [ ] `check_api_usage.py` OK; `api_client.js` khớp generator.
- [ ] `ui_audit.js` 1440 + 390 cho `#/contracts`, `#/budget/opex`, `#/budget/item?...`, `#/docbundles`: không lệch hàng / cắt chữ / cuộn ngang.

# Sửa sau Gate 1 (xem CHALLENGES-finance-flow.md C-01..C-10 — ưu tiên hơn D1–D9 ở trên khi mâu thuẫn)

# Task — PR 1 (chuỗi hợp đồng → đợt → chứng từ)
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| F-01 | Backend hợp đồng: `value_amount` (+CHECK), `contract_value` dùng nó, `PUT /value`, điền sẵn khi tạo (Opex / `proposalCode`), `contract_step` + `_next`, `step` trong danh sách + `GET /contracts/steps`, `related` trong chi tiết, `payments/plan`; generator; test | — | Cao | done |
| F-02 | Backend chứng từ: bulk attach-items all-or-nothing, `_next` bước docs (C-01); test | F-01 | Cao | done |
| F-03 | Frontend hợp đồng: kết luận từ `/steps`, nút bước kế, thanh bước cha, giá trị + sửa giá trị, Liên quan, hộp thoại lịch theo mẫu | F-01 | TB | done |
| F-04 | Frontend: gắn hàng loạt ở checklist, tờ trình → Tạo hợp đồng, `spCodeLink` | F-02, F-03 | TB | done |
| F-05 | Gate 2, /simplify, /security-review, docs | tất cả | — | done |

# PR 2 (PR #300 đã merge) — critique 07/12/2026 lần 2: 25/40
Nguồn: `.impeccable/critique/2026-12-07T13-15-03Z__frontend-js-views-spend-js.md`. Chủ sản phẩm chọn: ưu tiên *trạng thái khớp nhau*;
phạm vi *tất cả + vỏ app*; đợt của hợp đồng chưa ký *hiện, không báo*.

## Quyết định thêm
- D18 — (Chủ sản phẩm, 07/12) **Editor được nhập giá trị hợp đồng** khi tạo / khai lịch; approver vẫn sửa được. Giữ nguyên hành vi hiện tại, không thêm chặn.
- D10 — **Đợt chưa đến bước**: đợt `pending` của hợp đồng chưa `signed` (nháp / đàm phán / final) không tính “thiếu hồ sơ” ở bất cứ đâu
  (`_global_counts.missingDocs`, Inbox, nhắc hạn, kết luận trang Đợt thanh toán, `requiredMissing` vẫn trả nhưng hàng ghi “Chưa đến bước”,
  tone trung tính). Vẫn tạo / sửa / lập lịch được.
- D11 — **Thanh bước một chiều**: trong `workflow.steps`, mọi bước sau bước hiện tại hiện `todo` (không `done`) dù dữ liệu đã có;
  bước hiện tại = bước chưa xong đầu tiên.
- D12 — **Kết luận Hồ sơ chứng từ** lấy số “đợt đang chờ chứng từ” (D10: chỉ hợp đồng đã ký) thay vì chỉ trạng thái tách; không còn AN TOÀN khi có đợt chờ.
- D13 — **Mã hợp đồng trên Opex suy ra**: chi tiết / danh sách Opex hiện mã các hợp đồng đã gắn (link); ô `contractRef` chỉ hiện chỉ đọc khi có giá trị cũ
  và không có hợp đồng gắn (thay D9 cũ). Nhập Excel giữ nguyên cột.
- D14 — **Gắn tài liệu đã tách = liên kết**: gắn hàng loạt (và `attach-to-payment` từng dòng) thêm `DocLink(bundle → payment)` nếu hồ sơ chưa liên kết
  với đợt / hợp đồng đó (idempotent, cùng commit); khối Liên quan của hợp đồng thấy hồ sơ.
- D15 — **Khung đợt thanh toán**: bấm một đợt (trang Đợt thanh toán, Inbox, bước tiếp) mở khung của đợt: đầu khung = hợp đồng (link) + dòng Opex/Capex (link) +
  số tiền / hạn / trạng thái; checklist (dùng lại renderer `payRender` cho một đợt); tài liệu đã tách khớp + nút gắn hàng loạt; nút chính theo bước
  (Nộp hồ sơ / Ghi nhận thanh toán). Hàng đợt có nội dung hợp đồng; bỏ lặp “Đợt 1 · Đợt 1”.
- D16 — **Mẫu đầu khung**: mọi khung chi tiết Tài chính (Opex, Capex, hợp đồng, đợt, tờ trình, hồ sơ chứng từ): [nút chính] [phụ] … [⋯ menu: Xoá…].
  Một helper dùng chung (`spActionsHtml` hoặc tương đương), không chép.
- D17 — **Vỏ app**: số đếm trên rail ≥ 11 px (`base.css`), kiểm không vỡ ở 390 px (tab đáy).

## Task PR 2
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| F-11a | D10 + D12 theo C-23/C-24: biểu thức "đến bước" dùng chung, missingDocs / tone thiếu hồ sơ / requiredMissing nhãn / kết luận Hồ sơ chứng từ | — | Cao | done |
| F-11b | D11 theo C-26 + Gate 2 F3: contract_step dùng `reached` (HĐ nháp đã trả → bước nộp / trả) | F-11a | TB | done |
| F-11c | D14 theo C-25 (link hợp đồng khi gắn) | F-11a | Cao | done |
| F-12 | Ngưỡng D7 theo C-02 | F-11b | Cao | done |
| F-13 | Khung đợt D15 + D13 theo C-27 | F-11c | TB | done |
| F-14a | Hồ sơ khoản chi backend (endpoint + test số truy vấn) | F-12, F-13 | Cao | todo |
| F-14b | Hồ sơ khoản chi frontend (trang, routes, nút mở) | F-14a | TB | todo |
| F-15 | P2 + polish + D16 + D17 | F-14b | TB | todo |
| G-1 | Chặn mất dữ liệu: xác nhận đóng / rời khi chưa lưu, Esc trả focus (GAP-36) | F-15 | Cao | todo |
| G-2 | Kiểm form tại chỗ, 409 giữ dữ liệu + "Mở bản mới nhất" | G-1 | TB | todo |
| G-3 | "Đã …" trong dòng trạng thái + Hoàn tác (ngừng khoản, ghi nhận thanh toán) | G-2 | TB | todo |
| G-4a | Thuật ngữ + ⓘ + trạng thái rỗng: Ngân sách / Kế hoạch / Nhập Excel | G-3 | Thấp | todo |
| G-4b | Thuật ngữ + ⓘ: Hợp đồng / Đợt / Tờ trình / Hồ sơ | F-13, G-4a | Thấp | todo |
| G-5 | Bộ lọc nhớ được (hash + uiPref), Opex dùng uiListKeys / uiPaneOrDialog | G-4a | TB | todo |
| G-6 | Tờ trình: danh sách → khung chi tiết | F-15 | TB | todo |
| G-40 | Phần thêm để lên 40/40: X-1..X-12 + spike S-1 trong `.vibe/GAP-40.md` (Gate 1 trước khi code) | G-6 | Cao | todo |
| F-16 | (gồm: tạo dữ liệu demo đủ Opex / đợt / hồ sơ trước critique)  Gate 2, /simplify, /security-review, docs, critique lại | tất cả | — | todo |
