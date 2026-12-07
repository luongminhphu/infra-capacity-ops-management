# CHALLENGES — Tài chính PR3 (critique 29 → ≥ 36)
PR2 (#301) đã gom vào `HISTORY.md`; bản đầy đủ `git show 398720b:.vibe/CHALLENGES.md`.

## Gate 1 PR3 (PASS WITH CONCERNS)
- F1 Major P-6 gốc là cả app `replaceState` → Accepted: push ở cú bấm `data-nav-link` (cờ popstate, giữ `history.state.uiSheet`, không mang `?query` sang trang khác), gộp G1-F5 (`hashchange` hỏi `uiMayLeave`); rủi ro Cao; kiểm Playwright 3 trang ngoài Tài chính + sheet 390. Chủ sản phẩm đồng ý đổi Back toàn app (07/12).
- F2 Major race ở `routes.js` → Accepted vào P-6: `get` ưu tiên `pending`, `set` xoá `pending`, `syncNavState` sau khi áp; spend + infra.
- F3 Major P-7 → Accepted: một `_bad(msg, field=None)` dùng chung (`spend/errors.py`), danh sách hữu hạn (ngày kết thúc < bắt đầu, số tiền, mã trùng, mã không tồn tại) trên Opex / Capex / HĐ / Đợt; handler chỉ `RequestValidationError`, 422 tự raise giữ nguyên; ô theo `name` = khoá API, không thấy ô thì dòng lỗi khung như cũ; lỗi máy chủ qua `setCustomValidity`, xoá khi gõ lại.
- F4 Major P-2 → Accepted: sửa trong `budget_plan.summary` (trường mới `deltaOpexPct` / `deltaCapexPct`, giữ `deltaPct` một bản), `byCategory` so cùng loại, Capex chỉ so khi có dòng `kind=capex`, Excel đọc cùng trường + "trong trần" chỉ khi có trần; test 3 ca. Tổng quan "So với năm nay" → P-2b (trang + PDF + Excel + bản tin AI cùng trường).
- F5 Major P-3a → Accepted: `spOnce` kiểm form theo `data-validate`, không theo class (đóng Q2); dòng đầu khung 3 trạng thái: làm được / "Chờ <vai trò>: <việc>" / đã xong; Tờ trình / Hồ sơ / Đợt: bước kế theo trạng thái của chính hồ sơ, một bảng mỗi loại ở JS (không phải chuỗi workflow).
- F6 Major vá triệu chứng → Accepted: PLAN thêm bảng "mức 4 nghĩa là gì"; trước P-10 agent rà bảng đó 9 trang × 2 khổ; lỗi dạng lặp thành kiểm tĩnh (tiền tố tiêu đề lặp, heading nhảy cấp, ô gõ mã không danh sách); P-10 tối đa 2 vòng. Đích giữ ≥ 36, chặn dưới H4 ≥ 3.
- F7 Major thứ tự → Accepted: P-3a → P-1 → P-7 → P-5 → P-3b → P-4a → P-4b → P-9; P-2 / P-6 song song; P-8 tách 8a picker mọi ô gõ mã (select / combobox thật, không datalist) / 8b Ctrl K / 8c đợt %.
- F8 Minor → Accepted: "Gần đây" = pref server mới trong `_clean_prefs` + test, chỉ hồ sơ Tài chính, lọc quyền khi hiện; đợt % dùng chung cách làm tròn với `ctPlanSave` (đợt cuối nhận phần dư), test 30/30/40 % của 1.000.000.001 đ.
- F9 Minor → Accepted: không đổi phép đếm; đổi nhãn ("Hết hạn trong 12 tháng" / "Sắp hết hạn ≤ N ngày").
- Q4 dao động critique → Deferred (tốn 2 lượt chấm; P-10 chấm dual-agent như cũ).
- A1–A4 → ghi vào brief P-1 / P-9 / P-3a (xác định đúng phần tử trước khi sửa; Hướng dẫn hỏng ở `spend-item`; nhãn "Chỉ điền dữ liệu" đổi động từ).

## Gate 2 P-3a (07/12) — PASS WITH CONCERNS, sửa ở P-3c
- F1 [Major] nút chính Tờ trình nháp ghi "Soạn file" nhưng gọi AI → Accepted: nhãn theo cờ AI ("Soạn bằng AI" khi bật).
- F2 [Major] "Đã xong — Hoàn tất" khi còn việc vai trò khác → Accepted: helper không nói "Đã xong" khi `wf.terminal` (chỉ nhãn), có `wf.note` hoặc bước `warn`; Opex `planned` → nút chính "Xác nhận" cho approver, "Chờ người duyệt: Xác nhận" cho người khác; Capex có lệnh theo `status` còn lại cũng vậy. Q1: suy theo `status` ở JS (dữ liệu hồ sơ, không phải suy chuỗi workflow) — đổi backend để sau nếu P-R thấy lệch.
- F3 [Major, quy tắc 12] mẫu 3 trạng thái chép 5 nơi → Accepted: một helper `spHead` ở `spend.js`, bảng bước chỉ giữ dữ liệu, dùng `spNextLabel`.
- F4 [Minor] `split` / `retry` / Tách mất kiểm ngày → Accepted: `data-validate`.
- F5 [Minor] nhiều "Bước tiếp:" trong khung HĐ → Accepted: danh sách đợt nhãn trần + `btn-secondary`, không tag state.
- F6 [Minor] Hướng dẫn lệch nhãn → Accepted.
- A1 (tag dài ở 390) → kiểm trong P-3c bằng ui_audit; A2 (`SP_ROLE` thiếu vai trò) → fallback "Chờ người có quyền".

## Gate 2 P-6 (07/12) — PASS WITH CONCERNS, sửa ở P-6b (sau P-1 vì chung ui.js / spend*.js)
- F1 [Major] `navigateTo()` trực tiếp từ view (palGo Ctrl K, spend, spend_docs, spend_workspace, executive) không push, mang `?query`, không hỏi → Accepted (Q2 = mở phạm vi): view gọi `goPage`; `goPage` hỏi `uiMayLeave()` + đóng dialog; kiểm tĩnh "view không gọi `navigateTo(`" (A2).
- F2 [Major] "Ở lại" pushState(oldURL) phá stack → Accepted: ghi chỉ số vào `history.state`, hoàn tác bằng `history.go(±n)` / `history.back()` + cờ bỏ một hashchange; chi tiết điện thoại dùng cơ chế `uiSheet` (push khi mở, Back đóng) thay nhánh riêng (Q1 tự hết).
- F3 [Major] `uiMayLeave` chỉ biết `uiDirty` → Accepted: một hàm "có gì chưa lưu" chung cho `beforeunload` và `uiMayLeave` (gồm `dbIsDirty`, `solState` / `scState`).
- F4 [Minor] listener hashchange của view chạy trước khi trả lời → Accepted: router phát sự kiện "đã cho đi", view nghe sự kiện đó.
- F5 [Minor] Back hai lần khi đang hỏi → Accepted: single-flight.
- F6 [Minor] cờ 50 ms → Accepted (hết khi làm F2).
- F7 [Minor, có từ trước] mục `uiSheet` mồ côi → Accepted: id tăng dần.

## Gate 2 P-6b vòng 2 (07/12, vòng cuối) — PASS WITH CONCERNS; F1/F2/F4/F5/F6 vòng 1 đã hết → P-6c (sau P-7, chung ui.js)
- F1 [Major] điện thoại: sửa đoạn Hồ sơ chứng từ bằng click rồi × → mất không hỏi, sau đó hỏi nhầm → Accepted: `uiMarkDirty(root)` gọi từ sửa bằng click của spend_docs khi host là `#spDialog`; `uiRegisterUnsaved(dbIsDirty, clear)`. Giữ `uiMayCloseDialog` chỉ xét `uiDirty`.
- F2 [Minor] id sheet trùng sau reload → Accepted: khởi tạo `uiHist.sheet` từ `history.state`.
- F3 [Minor] mục không `idx` (owner_portal replaceState null, tab cũ) → Accepted: owner_portal dùng `uiReplaceHash`; lùi về mục không idx thì "Ở lại" không đoán hướng.
- Lo 1: popstate + hashchange cùng `uiRestore()` → Accepted: restore một lần.
- Lo 2 / Q1 / A1: `spCloseDialog()` / `close()` trước `goPage` (spend.js ~63, spend_docs.js ~139, ~227) → Accepted: bỏ, để `goPage` đóng (từ chối thì giữ dialog + selection).
- A2: kiểm tĩnh thêm `history.pushState` / `replaceState` trong views → Accepted.
- WebKit / Safari iOS chưa kiểm → Deferred: máy không có WebKit; kiểm trên iPhone thật khi staging.

## Gate 1 biểu đồ Tổng quan (07/12) — PASS WITH CONCERNS
- F1 [Blocker] dòng tiền theo tháng chưa định nghĩa → Accepted: cùng tập khoản / hợp đồng với `execution.for_report` (dùng lại `ids`, hàm ở `execution.py`, không trong `build_budget_report`); trục = tháng của các FY đã lọc + cột "Trước" / "Sau" / "Chưa có hạn", > 24 tháng gom quý; đã trả theo `paid_at` (số `coalesce(paid_amount, amount)`), chưa trả theo `due_date`; test hằng đẳng thức Σ đã trả = `execution.totals.paid`, Σ chưa trả = Σ `amount` đợt chưa trả; ca `paid_amount ≠ amount`, `due_date` None, `fiscal_start_month ≠ 1`.
- Q1 (Opus quyết, không hỏi): giữ cả hai, nhãn nói rõ "theo năm của khoản" (khối năm) và "theo ngày trả / ngày hạn" (dòng tiền).
- Q2: tách 3 series đã trả / còn lịch — đã ký / còn lịch — chưa ký (đúng ≤ 3 màu MASTER §8).
- F2 [Major] 3 biểu đồ lặp bảng → Accepted: bỏ cột chồng năm, thanh ngang loại / NCC; khối năm thành bullet (ngân sách = thanh, lịch = vạch, đã trả = phần tô); bảng NCC thêm dòng "Khác (n NCC + chưa gán)" từ backend + câu "3 NCC lớn nhất chiếm x %".
- F3 [Major] heatmap → Accepted: hàng = `categoryGroup` + Tổng, cột "Quá hạn" + tháng của đúng cửa sổ (> 18 tháng gom quý), dựng từ `exp_rows` cùng vòng với `quarters` (test Σ = Σ `expiringByQuarter.total`), bảng HTML tô nền nấc phân vị, 390 px xoay trục, tương phản 5 nấc × 2 theme đo trong `.vibe/ref/contrast.py`.
- F4 [Major] độ phủ lịch thanh toán → Accepted: dòng phụ "Theo lịch thanh toán đã khai: x / y khoản, phủ z % ngân sách"; thấp (< 20 %) thì trạng thái rỗng nói bước kế; `totals` thêm số khoản chưa có hợp đồng.
- F5 → Accepted (giữ handle, destroy, tắt animation). F6 → Accepted (trường mới tuỳ chọn ở JS). F7 → Accepted (bỏ ô bấm; tiêu đề tháng không tương tác lần này).
- Q3 (dữ liệu thật) → Deferred: không có DB staging trong phiên; dòng phụ độ phủ + trạng thái rỗng thay cho spike.

## Gate 2 P-7 (07/12) — PASS WITH CONCERNS
- F1 [Major] listener `input` một lần của `uiFieldError` xoá nhầm lỗi ngày của client → Accepted → P-7b: chỉ gỡ khi `validationMessage` còn đúng lỗi máy chủ; ô ngày để tự chấm lại. Q1: chấp nhận lỗi máy chủ ở ô ngày mất khi blur (ô tự chấm lại giá trị).
- F2 [Minor] `value_error` của validator tự viết thành "Dữ liệu không hợp lệ." → Accepted, Opus sửa trong main.py (lấy `msg` bỏ tiền tố, ≤ 200).
- F3 [Minor] `field` lặp khoá client gửi / mất chỉ số dòng → Accepted, Opus sửa: `field` chỉ khi một cấp và khớp `[A-Za-z_]\w{0,63}`; `except Exception`.
- F4 [Minor] lỗi khung cũ còn khi lỗi chuyển sang ô → Accepted → P-7b: `uiFieldError` true thì xoá lỗi khung; customValidity máy chủ gỡ ở đầu lần Lưu kế.

## Gate 2 P-11 (07/12) — PASS WITH CONCERNS → P-11b
- F1 [Major] FY không liền nhau → tiền năm giữa vào "Sau" → Accepted: trục liền min..max FY + test.
- F2 [Minor] ma trận hết hạn không giới hạn cột → Accepted: tối đa 12 quý (hoặc 18 tháng) + cột "Sau", hằng đẳng thức giữ.
- F3 [Minor] mẫu số `coverage` khác số trang → Accepted ở P-12 (nhãn "khoản / dự án", dùng `coverage.*`, thanh chặn 100 %); backend giữ.
- F4 [Minor] quy tắc 12 → Accepted: `add_months` / `fiscal_quarter` về `fiscal.py`, không load settings lần hai, truyền totals xuống, import đầu file, nhãn nhóm một nguồn (backend `label`, P-12 không dùng `SP_GROUPS` cho ma trận), dọn test.
- F5 [Minor] test nối dây endpoint + Capex → Accepted.
- Q1 đợt quá hạn chưa trả → P-12: không thêm màu (≤ 3 series); tháng đã qua có nền dải nhạt + tooltip "quá hạn chưa trả". Q2: bỏ `quarterKey` của cashflow nếu P-12 không dùng. A1 ghi P-12 không nói "tổng cột = Lịch thanh toán". A2 chấp nhận 43 cột.

## Gate 2 P-11b + P-12 (biểu đồ Tổng quan)
- F1 [Major] bullet so đã trả cả khoản với ngân sách đã lọc → Accepted: lọc loại / NCC / số tiền thì bỏ phần tô + vạch, ghi một câu (Q1: khối execution vẫn theo cả khoản, đã ghi chú).
- F2 trục dòng tiền dài khi lọc năm xa nhau → Accepted: năm lọc cách nhau < 10 (test). F3 bảng NCC rỗng + "Chưa gán" → Accepted.
- F4 quá hạn: "Trước" tính là đã qua, tháng theo giờ VN, bỏ câu dải nền khi gộp quý → Accepted (quý không tô dải: chấp nhận).
- F5a chữ "càng đậm" sai ở theme tối → Accepted. F5b vẽ lại khi đổi theme → Deferred (chung mọi Chart.js, sửa ở `uiChart` nếu làm). F6 tiêu đề theo quý / tháng → Accepted; số khoản chỉ ở `title` → Rejected (số tiền đã hiện, bảng xem kèm).

## Gate 2 P-8a (ô chọn mã) — PASS WITH CONCERNS → P-8a2
- F1 [Major] mã ngoài danh sách đã tải (> 200 Opex, tải lỗi) bị bỏ âm thầm → Accepted: chữ khớp dạng mã (`^[A-Z]{2,4}-\d{4}-\d+$`) nhận nguyên văn (kind theo tiền tố), máy chủ kiểm như cũ; chữ khác → `setCustomValidity("Chọn một mục trong danh sách")`, không xoá; dán "A, B" tách như code cũ.
- F2 [Major] `spFold` thay `đ` trước khi hạ chữ → Accepted + assert.
- F3–F6 [Minor] danh sách che lỗi ô (mở chỉ khi gõ / ↓ / click), chọn chuột phát `input`, `spCodeFill` giữ chữ đang gõ, ↑ đầu tiên, "Không tìm thấy", Tab chọn mục đang tô, bấm lại bỏ chọn → Accepted.
- F7 tải thừa → Accepted: `spCodeLists(kinds)`; CSS chip bị `.sp-form .field span` đè → Accepted. Q1 tìm phía máy chủ → Deferred (F1 đủ an toàn).

## Gate 2 P-8c (đợt % ↔ tiền) — PASS WITH CONCERNS → P-8c2
- F1 [Major] sửa đợt có % mà ô tiền rỗng → máy chủ tính lại amount (hồi quy) → Accepted: chế độ sửa luôn điền `editP.amount` như trước; chỉ khi người dùng đổi ô % mới xoá tiền và tự tính. Test API "PUT chỉ đổi tiêu đề giữ amount".
- F2 [Major] quy tắc tiền của form (% + đợt hoàn tất 100 % nhận dư, loại chính nó) chép tay trong `payFormSync`, không test → Accepted: hàm thuần `spInstalmentAmount` cạnh `spSplit`, parity với API thật.
- F3 [Minor] phần dư âm → 500 → Accepted: backend 400 `field="percent"` + test. F4 [Minor] "30% = —" → Accepted.
