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
- [ ] `pytest tests -q -m "not slow"` pass; test mới: `contract_step` mọi trạng thái; ngưỡng D7 (ngân sách 99 / 100 / 101 triệu với ngưỡng 100 triệu);
  lịch đợt `split` 30/70 của 100.000.001 đ (30.000.000 + 70.000.001), `cycle` quý cho 12 tháng (4 đợt, hạn đúng); bulk attach 2 cặp ok + 1 cặp sai;
  workspace: số truy vấn cố định khi 1 và 5 hợp đồng.
- [ ] `ctVerdict` trên demo có hợp đồng nháp → không còn “AN TOÀN”.
- [ ] `check_api_usage.py` OK; `api_client.js` khớp generator.
- [ ] `ui_audit.js` 1440 + 390 cho `#/contracts`, `#/budget/opex`, `#/budget/item?...`, `#/docbundles`: không lệch hàng / cắt chữ / cuộn ngang.

# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| F-01 | Backend D1 + D2 + D4: cột `value_amount`, điền sẵn khi tạo (kể cả `proposalCode`), `contract_step`, `step` / `flow` / `related` trong API hợp đồng, endpoint lịch đợt; test | — | Cao (schema, tiền) | todo |
| F-02 | Backend D5 + D7: bulk attach, `_next` bước docs, ngưỡng trong settings + workflow; test | F-01 | Cao (workflow) | todo |
| F-03 | Backend D8: endpoint workspace; test số truy vấn; chạy generator | F-01, F-02 | TB | todo |
| F-04 | Frontend hợp đồng: kết luận, nút bước kế, thanh bước cha, giá trị, Liên quan, hộp thoại lịch đợt theo mẫu | F-01 | TB | todo |
| F-05 | Frontend D5 + D6: gắn hàng loạt ở checklist + gợi ý trên hồ sơ, tờ trình “Tạo hợp đồng”, `spCodeLink`, điều hướng không setTimeout; ngưỡng ở Quản trị | F-02, F-04 | TB | todo |
| F-06 | Frontend D8: trang Hồ sơ khoản chi + route + nút từ khung Opex / Capex | F-03, F-05 | TB | todo |
| F-07 | P2 D9 | F-06 | Thấp | todo |
| F-08 | Gate 2, `/simplify`, `/security-review`, docs `huong-dan-chi-tiet.md` | tất cả | — | todo |
