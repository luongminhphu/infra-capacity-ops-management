# Challenges — finance flow (Gate 1, 07/12/2026)

## C-01 [Blocker] Bước docs dẫn vào checklist đã khoá (F1)
- Quyết định: Accepted. Bước `docs` (đợt đã trả thiếu chứng từ) → hành động "Liên kết hồ sơ chứng từ đợt N · HĐ" (mở hợp đồng tại khối hồ sơ, `save_links`), nằm trong nhánh `finished` của `_next`, ưu tiên trước "Gia hạn". Gắn hàng loạt thuộc bước `payment` (đợt pending).
## C-02 [Blocker] Ngưỡng D7 làm mất dòng khỏi tổng hợp / kéo lùi dòng (F2)
- Quyết định: Accepted, chuyển PR 2. Chủ sản phẩm: so sánh **sau VAT** (budget hiện có), **mỗi năm một tờ trình** (dòng gia hạn cũng áp), **chặn mềm**. Luật: bước theo ngưỡng chỉ bắt buộc khi dòng chưa có hợp đồng **riêng**; dòng đã có hợp đồng riêng mà thiếu → `warn` (không kéo lùi). `summary` liệt kê cả `proposal` / `quote`; `_next` có nhánh `proposal` (soạn tờ trình) và `quote` (chỉ điều hướng trang báo giá sẵn có). Test: dòng đang trả + bật ngưỡng; dòng kế thừa; Σ summary = số dòng mở.
## C-03 [Major] value_amount thành cơ sở tiền thứ hai (F3)
- Accepted: `contract_value()` = `value_amount` nếu có, không thì ngân sách như cũ. Lịch mẫu dùng chung hàm chia % với `_apply` (ROUND_HALF_UP, đợt cuối nhận phần dư). NULL → không so sánh. Mức so với ngân sách tính ở `execution` (Σ giá trị hợp đồng của dòng), bỏ khi dòng có chuỗi gia hạn.
## C-04 [Major] Hợp đồng đã ký không sửa được giá trị (F4)
- Accepted: endpoint riêng `PUT /contracts/{code}/value` (approver, audit trước/sau, mọi trạng thái); `payments/plan` nhận `value` tuỳ chọn và ghi luôn nếu hợp đồng chưa có. Nhập Excel: Deferred.
## C-05 [Major] Gắn hàng loạt ghi đè / không một commit (F5)
- Accepted: `POST /spend/contracts/{code}/payments/{pid}/documents/attach-items` body `{pairs:[{bundle, itemId, documentId}]}`; mọi documentId thuộc đợt; từ chối trùng; dòng đã có file → bỏ qua (báo); kiểm hết trước khi ghi; all-or-nothing (tách lõi `attach_bytes` thành store/finalize/discard). Gợi ý gán 1–1. Không tick `done` (người xác nhận từng dòng — quy ước hiện có).
## C-06 [Major] Điền giá trị từ báo giá / Opex sai nghĩa (F6)
- Accepted: điền sẵn là gợi ý kèm nguồn; bỏ khi `stated_total` NULL, ngoại tệ không có tỷ giá, hoặc tờ trình gắn > 1 Opex. `proposalCode` khi tạo phải cùng dòng.
## C-07 [Major] D8 lặp khung Opex/Capex, phạm vi quá lớn (F7)
- Accepted: tách PR. PR 1 = hợp đồng + đợt + chứng từ + tờ trình→HĐ + liên kết. PR 2 = D7 + D8 (dùng chung hàm dựng `_detail`) + D9.
## C-08 [Major] contract_step lệch _next (F8)
- Accepted: một bảng luật `contract_step(c) -> {key,label,action,role}`; `_next` nhánh contract gọi nó; bỏ "chuyển đàm phán" khỏi chuỗi; nháp 0 bản có 2 lối (tải v1 / ký thẳng bản quét). Test khoá nhãn hai nơi.
## C-09 [Minor] Biên lịch cycle (F9)
- Accepted: dùng helper kỳ sẵn có (`budget_plan` / `fiscal`); kỳ lẻ → đợt cuối ngắn; ngày 29–31 kẹp cuối tháng; ≤ MAX_PAYMENTS; IntegrityError → 409; `one_time` / Capex chỉ có `full` / `split`.
## C-10 [Minor] Khác (F10)
- Accepted: đếm bước hợp đồng ở backend (`GET /spend/contracts/steps`); frontend chịu thiếu trường khi gặp pod cũ; CHECK `value_amount >= 0`; chạy full pytest trước khi đóng; setTimeout ở `spend_quote.js` giữ nguyên (vùng báo giá không đổi) — chỉ sửa `spend_renovation.js` nếu có.

# Gate 2 — F-01a/b (07/12/2026)
## C-11 [Major] Opex value chụp cứng amount_gross → mất fallback ngân sách sống
- Accepted → F-01c: tạo từ Opex KHÔNG ghi `value_amount` (NULL = theo ngân sách sống); `_detail` trả `referenceValue` = `contract_value()` + `valueSource` "Theo ngân sách khoản Opex <mã>" khi NULL. `contract_value` coi 0 như NULL. Chỉ ghi khi người nhập / lấy từ báo giá.
## C-12 [Major] plan: IntegrityError ở flush → 500; split ra số âm
- Accepted → F-01c: bọc cả vòng lặp + commit; đợt ≤ 0 → 400 "Giá trị nhỏ hơn số đợt".
## C-13 [Minor] Tiêu đề kỳ cycle sai với ngày 29–31
- Accepted → F-01c: cuối kỳ k = đầu kỳ k+1 − 1 ngày (tính từ gốc); assert tiêu đề.
## C-14 [Minor] PUT /value thiếu khoá xoá giá trị; plan bỏ qua value khác
- Accepted → F-01c: thiếu khoá `value` → 400; plan với `value` ≠ giá trị hiện có → 409.
## C-15 [Minor] Test audit phụ thuộc thứ tự
- Accepted → F-01c: lọc theo mã hợp đồng.
## C-16 [Minor] /steps tải dòng thừa, _detail thêm ~12 truy vấn
- Deferred (số truy vấn cố định, quy mô nhỏ); xem lại ở /simplify.
## Q1 stated_total có thể trước VAT
- Accepted → F-01c: chỉ điền giá trị từ báo giá khi `stated_vat` có giá trị; NCC báo giá vẫn áp kể cả khi không điền giá trị (A3).
## Q2 cycle tạo đợt quá hạn cho kỳ đã qua
- Deferred → F-03 (frontend): hộp thoại báo "N kỳ đã qua" trước khi tạo; đánh dấu đã trả dùng lối legacy sẵn có.
## Q3 chia đều theo số kỳ dù kỳ cuối ngắn
- Rejected (đúng brief, sửa tay được từng đợt; ghi trong docs).
## Q4 tờ trình chưa duyệt làm nguồn giá trị
- Accepted → F-01c: `proposalCode` phải `approved` (400 nếu không).
## A4 hợp đồng nhập cũ đã trả hiện "Liên kết hồ sơ chứng từ" làm bước chính
- Accepted as intended (đúng bước Hồ sơ đang `warn` từ trước); ghi docs.

# Gate 2 vòng 2 — F-01c + F-02 (07/12/2026) — PASS WITH CONCERNS
## C-17 [Major] payment-plan gợi ý lại tài liệu đã gắn → Accepted → F-02b: bỏ item có sha256 trùng file đang ở checklist của BẤT KỲ đợt nào cùng hợp đồng (trả nhóm `attached`); cũng giải quyết Q1 (hồ sơ mức Opex gợi ý cho mọi kỳ).
## C-18 [Major] attach-items không khoá → Accepted → F-02b: `attach_many` khoá `ContractPayment` (`with_for_update`), refresh + kiểm lại `status` và `file_id` (dòng lô phải còn trống) trước khi ghi.
## C-19 [Major] editor đặt giá trị qua plan → Accepted (phương án 1): plan chỉ ghi `value` khi `contract_value()` không có (None/0); có giá trị tham chiếu mà `value` khác → 409.
## C-20 [Minor] giá trị 0 → Accepted: PUT /value và plan từ chối 0 (400 "Giá trị hợp đồng phải lớn hơn 0"); null mới là "theo ngân sách".
## C-21 [Minor] dung lượng lô → Accepted: Σ size_bytes > 100 MB → 413.
## C-22 [Minor] test nhánh commit lỗi → phủ bằng test tranh chấp của C-18.
## A1 hợp đồng không có Opex/Capex → Rejected: create_contract bắt buộc đúng một (400), FK RESTRICT.

# PR 2 — Gate 1 (07/12/2026)
## C-23 [Blocker] D10 giấu hợp đồng nhập cũ + cảnh báo đến hạn (F1)
- Accepted. "Đến bước" = hợp đồng `signed` HOẶC có đợt `submitted` / `paid` (hợp đồng cũ đã chạy). Một biểu thức dùng chung ở `spend/payments.py`
  (Python + SQL). D10 chỉ áp cho số / nhãn "thiếu hồ sơ"; đến hạn / quá hạn / Inbox giữ nguyên. Không chặn nộp hồ sơ trước khi ký (nộp xong = đến bước).
  Hợp đồng nhập Excel chưa có đợt trả: thiếu hồ sơ hiện "Chưa đến bước · tải bản ký" cho tới khi tải bản ký (đường sẵn có).
## C-24 [Major] Kết luận Đợt thanh toán lệch tone (F2)
- Accepted. `tone` giữ mức đến hạn / quá hạn; chỉ phần thiếu hồ sơ dùng "đến bước". `_global_counts.missingDocs` + D12 dùng cùng biểu thức; `overdue` / `open` không đổi.
## C-25 [Major] D14 liên kết sai đối tượng (F3)
- Accepted. Gắn tài liệu đã tách → `DocLink(bundle → contract)` (không phải payment), kiểm tồn tại sau khoá trong `attach_many`, cùng commit; tăng `row_version` của hồ sơ nếu có để trình sửa liên kết đang mở nhận 409.
## C-26 [Minor] D11 che sau khi tính blocking, giữ optional (F4) — Accepted; test Σ summary không đổi.
## C-27 [Minor] D13 tìm kiếm / tờ trình đọc contract_ref (F5) — Accepted: tìm kiếm Opex khớp cả mã hợp đồng gắn; tờ trình dùng mã hợp đồng gắn trước, contract_ref sau.
## C-28 [Major] Kích cỡ task (F6) — Accepted: F-11a (D10+D12), F-11b (D11), F-11c (D14); F-14a backend / F-14b frontend; F-15 sau F-14.
- Q2: D12 đếm đợt `pending` đến bước còn thiếu bắt buộc (= missingDocs); đợt đã trả thiếu chứng từ vẫn do bước Hồ sơ (C-01).
- A1: `reminders.py` không nhắc theo đợt → không sửa.

# PR 2 — Gate 2 F-11a
- F1 [Major] kết luận mất khi danh sách rỗng mà có đợt chờ → Accepted, sửa (Opus).
- F2 [Minor] → Accepted: tiêu đề khung "Đợt chưa nộp hồ sơ" + ghi "chưa đến bước thanh toán" theo `reached`.
- F3 [Minor] KPI trang Hợp đồng theo signed → Accepted vào F-11b (contract_step dùng `reached`).
- F4 [Minor] → Accepted: song song, ô tìm dùng lại số đếm.
- F5 [Minor] → Accepted: giữ "Còn thiếu: …" sau nhãn "Chưa đến bước thanh toán ·".
- A1: `contract_payments.contract_id` có index (models.py:388). Q1: giữ quyết định Q2.
# PR 2 — Gate 2 F-11c
- F1 [Major] deadlock attach_many ↔ save_links (FK key-share vs FOR UPDATE) → Accepted: khoá đợt `FOR NO KEY UPDATE`.
- F2 [Major] trang Hồ sơ giữ rowVersion cũ sau gắn hàng loạt → Accepted: callback mở lại bộ khi không có sửa dở.
- F3 [Minor] bộ chỉ liên kết đợt không hiện ở hợp đồng → Accepted: luôn thêm liên kết hợp đồng (một lần).
- A2 (>50 liên kết) Deferred.
# PR 2 — Gate 2 F-12
- F1 [Major] Capex đã duyệt chưa HĐ bị kéo lùi → Accepted (F-12b): "qua bước" = HĐ riêng hoặc Capex approved / in_progress → warn.
- F2 [Major] đang trình vẫn "Soạn tờ trình" → Accepted (F-12b): next = mở tờ đang có (pp-open).
- F3 [Minor] Opex sinh từ Capex → Accepted: không áp ngưỡng khi chỉ có inheritedContract; gia hạn vẫn áp (C-02).
- F4 [Minor] nhóm bước nhảy chỗ → Accepted: hiện khi ngưỡng > 0.
- F5 [Minor] → Accepted phần settings try riêng, nút trùng, đóng dialog; `ppOpenCreate size 200` Deferred (có từ trước).
- Q1 dòng gia hạn đang trả bị nhắc tờ trình → giữ luật chủ sản phẩm "mỗi năm một tờ trình" (chặn mềm, thanh toán vẫn làm được ở Hợp đồng / Đợt thanh toán); nêu trong báo cáo PR.
