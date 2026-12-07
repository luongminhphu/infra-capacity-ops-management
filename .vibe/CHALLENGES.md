# Challenges — finance flow

## PR1 (#300, đã merge) — gọn, chi tiết: `git show b79dfa9:.vibe/CHALLENGES.md`
### Gate 1 (07/12)
- C-01 [Blocker] Bước docs dẫn vào checklist đã khoá → Accepted: bước `docs` = "Liên kết hồ sơ chứng từ đợt N · HĐ" (nhánh `finished` của `_next`, trước "Gia hạn"); gắn hàng loạt thuộc bước `payment`.
- C-02 [Blocker] Ngưỡng D7 làm mất dòng khỏi tổng hợp / kéo lùi dòng → Accepted, chuyển PR2. Chủ sản phẩm: so **sau VAT**, **mỗi năm một tờ trình** (dòng gia hạn cũng áp), **chặn mềm**. Bước theo ngưỡng chỉ bắt buộc khi dòng chưa có hợp đồng **riêng**; có hợp đồng riêng mà thiếu → `warn` (không kéo lùi). `summary` liệt kê cả `proposal` / `quote`; `_next` có nhánh `proposal` (soạn tờ trình) và `quote` (chỉ điều hướng trang báo giá). Test: dòng đang trả + bật ngưỡng; dòng kế thừa; Σ summary = số dòng mở.
- C-03 [Major] value_amount thành cơ sở tiền thứ hai → Accepted: `contract_value()` = `value_amount` nếu có, không thì ngân sách; lịch mẫu dùng chung `_apply`; NULL → không so sánh; mức so ngân sách tính ở `execution`, bỏ khi dòng có chuỗi gia hạn.
- C-04 [Major] HĐ đã ký không sửa được giá trị → Accepted: `PUT /contracts/{code}/value` (approver, audit, mọi trạng thái); `payments/plan` nhận `value` tuỳ chọn. **Nhập Excel giá trị hợp đồng: Deferred.**
- C-05 [Major] Gắn hàng loạt ghi đè / không một commit → Accepted: `attach-items` `{pairs:[{bundle, itemId, documentId}]}`, kiểm hết trước khi ghi, all-or-nothing, dòng đã có file bỏ qua (báo), gợi ý 1–1, không tick `done`.
- C-06 [Major] Điền giá trị sai nghĩa → Accepted: gợi ý kèm nguồn; bỏ khi `stated_total` NULL, ngoại tệ không tỷ giá, hoặc tờ trình gắn > 1 Opex; `proposalCode` phải cùng dòng.
- C-07 [Major] D8 lặp khung, phạm vi lớn → Accepted: tách PR; PR2 = D7 + D8 (dùng chung hàm dựng `_detail`) + D9.
- C-08 [Major] `contract_step` lệch `_next` → Accepted: một bảng luật, `_next` gọi nó; bỏ "chuyển đàm phán"; nháp 0 bản có 2 lối (tải v1 / ký thẳng bản quét); test khoá nhãn hai nơi.
- C-09 [Minor] Biên lịch cycle → Accepted: helper kỳ sẵn có; kỳ lẻ → đợt cuối ngắn; ngày 29–31 kẹp cuối tháng; ≤ MAX_PAYMENTS; IntegrityError → 409; `one_time` / Capex chỉ `full` / `split`.
- C-10 [Minor] Khác → Accepted: đếm bước ở backend (`GET /spend/contracts/steps`); frontend chịu thiếu trường khi gặp pod cũ; CHECK `value_amount >= 0`; `setTimeout` ở `spend_quote.js` giữ nguyên.
### Gate 2 F-01a/b, F-01c + F-02
- C-11 [Major] Tạo từ Opex không ghi `value_amount` (NULL = ngân sách sống); `_detail` trả `referenceValue` + `valueSource`; `contract_value` coi 0 như NULL.
- C-12 [Major] plan: bọc vòng lặp + commit; đợt ≤ 0 → 400 "Giá trị nhỏ hơn số đợt". C-13 [Minor] cuối kỳ k = đầu kỳ k+1 − 1 ngày. C-14 [Minor] PUT /value thiếu khoá → 400; plan `value` khác → 409. C-15 [Minor] test audit lọc theo mã.
- C-16 [Minor] `/steps` tải dòng thừa, `_detail` thêm ~12 truy vấn → **Deferred** (số truy vấn cố định); xem lại ở /simplify.
- Q1 chỉ điền từ báo giá khi có `stated_vat`. **Q2 cycle tạo đợt quá hạn cho kỳ đã qua → Deferred → F-03** (hộp thoại báo "N kỳ đã qua"). Q3 chia đều dù kỳ cuối ngắn → Rejected (sửa tay được, ghi docs). Q4 `proposalCode` phải `approved`. A4 HĐ nhập cũ đã trả hiện "Liên kết hồ sơ chứng từ" → đúng ý, ghi docs.
- C-17 [Major] payment-plan bỏ item có sha256 trùng file ở checklist bất kỳ đợt nào cùng HĐ (nhóm `attached`). C-18 [Major] `attach_many` khoá `ContractPayment`, kiểm lại `status` + `file_id`. C-19 [Major] plan chỉ ghi `value` khi chưa có giá trị tham chiếu, khác → 409. C-20 [Minor] giá trị 0 → 400. C-21 [Minor] Σ > 100 MB → 413. C-22 [Minor] phủ bằng test tranh chấp C-18. A1 HĐ không có Opex / Capex → Rejected (bắt buộc đúng một, FK RESTRICT).

## PR2 — Gate 1 (07/12/2026)
- C-23 [Blocker] D10 giấu hợp đồng nhập cũ + cảnh báo đến hạn → Accepted. "Đến bước" = hợp đồng `signed` HOẶC có đợt `submitted` / `paid`. Một biểu thức dùng chung ở `spend/payments.py` (Python + SQL). D10 chỉ áp cho số / nhãn "thiếu hồ sơ"; đến hạn / quá hạn / Inbox giữ nguyên. Không chặn nộp hồ sơ trước khi ký (nộp xong = đến bước). Hợp đồng nhập Excel chưa có đợt trả: thiếu hồ sơ hiện "Chưa đến bước · tải bản ký" tới khi tải bản ký.
- C-24 [Major] Kết luận Đợt thanh toán lệch tone → Accepted. `tone` giữ mức đến hạn / quá hạn; chỉ phần thiếu hồ sơ dùng "đến bước". `_global_counts.missingDocs` + D12 cùng biểu thức; `overdue` / `open` không đổi.
- C-25 [Major] D14 liên kết sai đối tượng → Accepted. Gắn tài liệu đã tách → `DocLink(bundle → contract)` (không phải payment), kiểm tồn tại sau khoá trong `attach_many`, cùng commit; tăng `row_version` của hồ sơ để trình sửa liên kết đang mở nhận 409.
- C-26 [Minor] D11 che sau khi tính blocking, giữ optional → Accepted; test Σ summary không đổi.
- C-27 [Minor] D13: tìm kiếm Opex khớp cả mã hợp đồng gắn; tờ trình dùng mã hợp đồng gắn trước, `contract_ref` sau → Accepted.
- C-28 [Major] Kích cỡ task → Accepted: F-11a (D10 + D12), F-11b (D11), F-11c (D14); F-14a backend / F-14b frontend; F-15 sau F-14.
- Q2: D12 đếm đợt `pending` đến bước còn thiếu bắt buộc (= missingDocs); đợt đã trả thiếu chứng từ do bước Hồ sơ (C-01). A1: `reminders.py` không nhắc theo đợt → không sửa.

## PR2 — Gate 2 F-11a
- F1 [Major] kết luận mất khi danh sách rỗng mà có đợt chờ → Accepted, Opus sửa.
- F2 [Minor] tiêu đề khung "Đợt chưa nộp hồ sơ" + ghi "chưa đến bước thanh toán" theo `reached` → Accepted.
- F3 [Minor] KPI trang Hợp đồng theo signed → Accepted vào F-11b (`contract_step` dùng `reached`).
- F4 [Minor] song song, ô tìm dùng lại số đếm → Accepted. F5 [Minor] giữ "Còn thiếu: …" sau "Chưa đến bước thanh toán ·" → Accepted.
- A1: `contract_payments.contract_id` có index (models.py:388). Q1: giữ quyết định Q2.

## PR2 — Gate 2 F-11c
- F1 [Major] deadlock `attach_many` ↔ `save_links` (FK key-share vs FOR UPDATE) → Accepted: khoá đợt `FOR NO KEY UPDATE`.
- F2 [Major] trang Hồ sơ giữ rowVersion cũ sau gắn hàng loạt → Accepted: mở lại bộ khi không có sửa dở.
- F3 [Minor] bộ chỉ liên kết đợt không hiện ở hợp đồng → Accepted: luôn thêm liên kết hợp đồng (một lần).
- A2 (> 50 liên kết) **Deferred**.

## PR2 — Gate 2 F-12
- F1 [Major] Capex đã duyệt chưa HĐ bị kéo lùi → Accepted (F-12b): "qua bước" = HĐ riêng hoặc Capex approved / in_progress → warn.
- F2 [Major] đang trình vẫn "Soạn tờ trình" → Accepted (F-12b): next = mở tờ đang có (pp-open).
- F3 [Minor] Opex sinh từ Capex → Accepted: không áp ngưỡng khi chỉ có inheritedContract; gia hạn vẫn áp (C-02).
- F4 [Minor] nhóm bước nhảy chỗ → Accepted: hiện khi ngưỡng > 0.
- F5 [Minor] → Accepted phần settings try riêng, nút trùng, đóng dialog; `ppOpenCreate size 200` Deferred (có từ trước).
- Q1 dòng gia hạn đang trả bị nhắc tờ trình → giữ luật chủ sản phẩm "mỗi năm một tờ trình" (chặn mềm, thanh toán vẫn làm được ở Hợp đồng / Đợt thanh toán); nêu trong báo cáo PR.

## Gate 2 G-1 (Fable, 07/12) — PASS WITH CONCERNS
- F1 Major ô ngày / dropzone phát sự kiện tổng hợp → cờ không bật → Accepted → G-1b. Nút thêm/xoá dòng không bật cờ: Deferred (Minor).
- F2 Major Gia hạn / Ngừng ≥1024 px dialog kẹt + nhãn "chưa lưu" → Accepted → G-1b (đóng dialog ở nhánh pane của `spOpenDetail`, bỏ dòng 635).
- F3 Major hộp thoại lưu tại chỗ / chỉ xem hỏi sai → Accepted → G-1b (`uiMarkClean` trong `spMsg(ok)`, `data-nodirty`, bỏ target đã rời DOM).
- F4 Minor Esc trong lịch ở khung → Accepted → G-1b (`:popover-open`).
- F5 Minor hashchange đóng form dở không hỏi → Deferred (cần chặn điều hướng async; ghi Hoãn).
- F6 Minor Esc×3 / autofocus "Bỏ thay đổi" → Accepted phần focus vào nút ở lại → G-1b.
- Q1 form trong khung chi tiết → Deferred: các khung lưu ngay khi bấm (ngày ký, checklist), ghi Hoãn.
- Q2 `dbState.dirty` còn sau khi rời trang Hồ sơ → G-1b kiểm và sửa.

## Gate 1 G-40 (Fable, 07/12) — BLOCK X-1/X-2/X-3, còn lại PASS WITH CONCERNS
- F1+F2 Blocker X-2 (không có mã lô, nhập sửa cả khoản có sẵn, trao quyền xoá cho editor) → Deferred: PR riêng, cần chủ sản phẩm trả lời Q2 (editor được xoá thứ mình nhập?).
- F3+F4 Blocker X-1 (keepalive không có trong api client, báo "Đã xoá" trước khi máy chủ đồng ý, chọi G-3) → Deferred: xoá giữ hộp xác nhận (G-3). Hỏi chủ sản phẩm Q3 (Hoàn tác xoá = tạo lại từ snapshot, mã mới, mất file?) hoặc chờ xoá mềm.
- F5 Major X-3 (nháp localStorage lộ số liệu, vô hiệu G-1) → Deferred; nếu làm thì sessionStorage + G-1 vẫn hỏi.
- F6 Major `uiPref` allowlist cứng 4 KB → Accepted: G-5a backend thêm khoá `listFilter.<trang>` có kiểm hình dạng + test, trước G-5. X-8 phần "Gần đây" Deferred; X-10 chỉ Nhân bản (bỏ chế độ xem đã lưu).
- F7 Major "Xem hướng dẫn" xoá form → Accepted vào X-12 (showGuide chờ `uiMayLeave`, hoặc hiện nơi khác).
- F8 Major X-5 → Accepted, tách X-5a (backend `_bad` chung + field + handler 422 tiếng Việt + test) / X-5b (frontend).
- F9 Major X-9 → Deferred cùng PR X-2 (thao tác dữ liệu hàng loạt, đổi người nhận email nhắc hạn).
- F10 Major X-7 → Accepted: `c` / `x` chỉ khi listbox có focus, `/` toàn trang.
- F11 Minor thứ tự → Accepted. Q1 → **chấm lại critique sau G-3 + G-5** với demo đủ dữ liệu, rồi chỉ làm X cho tiêu chí còn < 4.

## Gate 2 milestone G-2..G-6 + Q-1..Q-5 (PASS WITH CONCERNS) → G-7
- F1 Major bộ lọc NCC Opex ghi `?vendor=` trùng deep link → Accepted: khoá hash `ven`.
- F2 Major Hoàn tác xoá Opex lệch bản gốc → Accepted: chỉ hiện khi `origin=manual` và trạng thái planned / active; câu báo nêu nhắc hạn có thể gửi lại; lỗi vẽ lại không bật lại nút.
- F3 Major Hoàn tác Sửa khoản Theo Capex → Accepted: không hiện Hoàn tác khi `managedByCapex`.
- F4 Major Q-1 đổi bước ở tầng dữ liệu → Accepted: bỏ ở `workflow.py`, `spFlowHtml` dựa `wf.terminal`; test workspace cho khoản `stopped`.
- F5 Minor → Accepted: Hoàn tác Duyệt trả `cpxReconcileMsg`.
- F6 Minor → Rejected (đã có chú thích trong câu "Đã lưu").
- F7 Minor → Accepted: dòng "Đã xoá · Hoàn tác" ghi ngoài khung chi tiết.
- F8 Minor → Accepted: `listFilter` chỉ lưu server, không đẩy localStorage lên.
- Q2 → Deferred (chưa có form nào lỗi; kiểm khi làm X-5b).
