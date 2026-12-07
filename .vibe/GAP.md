# GAP — Tài chính: từ 25 lên 36 rồi 40/40 (`/impeccable critique`)

Nguồn: rubric `.claude/skills/impeccable/reference/critique-rubric.md` (mức 3 = "most / minor gaps"; mức 4 = "every action / everywhere /
nearly impossible / right info at the right moment"); critique 06/12 (spend-js, spend-docs) + 07/12 (08:15, 10:44, 13:15 = 25/40).
Đọc code 07/12/2026, chỉ đọc. "KH" = đã có trong `PLAN-finance-flow.md` PR2 (D10–D18, F-11a…F-16), không đề xuất lại.
Phạm vi: Ngân sách, Tờ trình, Hợp đồng, Đợt thanh toán, Hồ sơ chứng từ, Báo cáo chi phí, Nhập Excel, Kế hoạch. Không đụng `spend_quote.js` / `solution.js`.

## 1. Điểm theo tiêu chí

| # | Tiêu chí | Nay | Sau G-x (đích 36) | Ước sau G-x | Còn thiếu để chắc 4 → task X |
|---|---|---|---|---|---|
| H1 | Trạng thái hệ thống | 3 | **4** | 4 | Đủ sau G-1 / G-3 + D12 / D15. Nhỏ: nhập Excel chỉ "Đang nhập…" (`spend_import.js:107`) |
| H2 | Khớp thực tế | 3 | **4** | 4 | Đủ sau G-4a / b |
| H3 | Kiểm soát / thoát | 3 | **4** | **3** | Xoá cứng không hoàn tác (X-1); nhập Excel không hoàn tác (X-2); "Soạn bằng AI" không dừng được; lệnh ngược chuyển trạng thái chưa rõ (S-1) |
| H4 | Nhất quán | 2 | 3 | 3 | KPI Capex / Kế hoạch viết tay `kpi-cell` (`spend_capex.js:50-53`, `spend_plan.js:140-148`), Đợt thiếu ô tìm (`payments.js:55`) → X-7, X-11 |
| H5 | Phòng lỗi | 2 | 3 | 3 | Không nháp tự động (X-3); NCC gõ tự do dễ trùng, ngày kết thúc không gợi ý, không cảnh báo Opex trùng (X-4a); đợt % ↔ số tiền, mã Opex / Capex của HĐ (X-4b) |
| H6 | Nhận ra hơn nhớ | 2 | **4** | 4 | Chắc hơn với "Gần đây" (X-8) |
| H7 | Linh hoạt | 3 | 3 | **3** | Chọn nhiều (X-9); phím `/` `c` (X-7); Ctrl K Gần đây + thao tác (X-8); nhân bản, chế độ xem đã lưu (X-10) |
| H8 | Tối giản | 2 | 3 | **3** | Đợt lặp số 3 lần (`payments.js:24-26`, `:50`); ô KPI "Năm tài chính hiện tại" (`spend.js:282`, `spend_capex.js:53`); chưa kiểm kê khối → X-11 |
| H9 | Khắc phục lỗi | 2 | **4** | **3** | Lỗi máy chủ không chỉ ô (`spend/service.py:171-313`), 422 FastAPI ra "Yêu cầu không hợp lệ (422)" (`api.js:30-31`) → X-5; tải file lỗi xoá file đã chọn (`spend.js:500`), nhập Excel không lọc dòng lỗi → X-6 |
| H10 | Trợ giúp | 3 | **4** | **3–4** | Hướng dẫn mở theo nhóm menu (`app.js:258-260`), không tìm được, thanh bước không nói "xong khi nào, ai làm" → X-12 |
| | **Tổng** | **25** | **36** | **~34–35** | Cần X-1…X-12 để lên 40 |

## 2. Bằng chứng chính (file:dòng)
- H1: lưu Opex / gia hạn / ngừng không có "Đã lưu…" (`spend.js:613-616`, `642-646`, `656-660`), lưu đợt im lặng (`spend_payment.js:131-134`) — MASTER §7 dòng 195; không dấu "Chưa lưu" trong `#spDialog` (mẫu `solution.js:22-39`).
- H2: "Final" (`spend_contract.js:8,81,189,214,242`), "NCC" (`spend.js:273,295`, `spend_contract.js:44`, `payments.js:41`), "UNC" (`spend_payment.js:60`), "PO", "FY", "go-live" (`spend_capex.js:46,251,283-284`), "sinh Opex" (`spend_capex.js:52,310`, `spend_import.js:25`). Opex / Capex không dịch (MASTER dòng 133, 250).
- H3: `uiPanelDialog` (`ui.js:201-219`) đóng ngay khi Esc / × / `data-sp-close`; không `beforeunload` (chỉ `solution.js:39`); lệnh ngược có sẵn: `reactivateOpex` (`api_client.js:614`), `undoPaid` (`spend_payment.js:140`); pane không xử lý Esc dù `app.js:207` hứa. Xoá cứng: `spend.js:521,488`, `spend_capex.js:219`, `spend_proposal.js:214`, `spend_contract.js:309`, `spend_payment.js:137`, `spend_docs.js:318`, `spend_plan.js:340`.
- H4: Opex chép `uiPaneOrDialog` (`spend.js:458-473`) và J/K riêng (`spend.js:355-369`); tờ trình mở bằng hộp thoại (`spend_proposal.js:182`, Enter `:52-55`); Báo cáo chi phí phải "Áp dụng" (`spend_report.js:106`), ô tiền thiếu `data-money` (`:102-103`); Nhập Excel dùng `<label class="btn">` (`spend_import.js:28`).
- H5: form `novalidate`, chỉ kiểm ngày / serial (`spend.js:388-393`, `562-611`); `uiRangeError` (`ui.js:359-366`) chỉ dùng ở `spend_contract.js:351,389`.
- H6: giải thích trong `title` của phần tử không focus / nút khoá: `spend.js:299`, `spend_capex.js:251`, `spend_plan.js:64,69,71`, `spend_proposal.js:33`; bộ lọc chỉ trong bộ nhớ (`spend.js:10`, `payments.js:6`).
- H9: 409 "Tải lại trang rồi làm lại" (`api.js:27`); lỗi ở `#spDialogMsg` cuối hộp thoại (`spend.js:379-385`).
- H10: hướng dẫn theo trang chỉ qua vỏ app / phím `?` (`app.js:252-262`); trạng thái rỗng chỉ "Bấm Thêm…" (`spend.js:308`, `spend_capex.js:73`, `spend_contract.js:72`, `payments.js:58,61`).

## 3. Task lên 36 (G-x, mỗi task một lần gọi coder)

| ID | Tiêu chí | File | Việc | Rủi ro |
|---|---|---|---|---|
| **G-1** Chặn mất dữ liệu | H3, H5, H1 | `ui.js`, `spend_docs.js`, `modules.css` | Đưa `solTrackDirty` / `solMayLeave` thành `uiTrackDirty(root)` / `uiMayLeave()` trong `ui.js` (không sửa `solution.js` lần này). `uiPanelDialog` theo dõi `input` / `change` trong `#spDialogBody`; Esc / × / `data-sp-close` → `uiConfirm('Có thay đổi chưa lưu. Bỏ các thay đổi này?', {okLabel:'Bỏ thay đổi'})`; đặt lại cờ khi mở hộp thoại mới / lưu xong; một `beforeunload` chung đọc cờ + `dbIsDirty()`. Chữ "Có thay đổi chưa lưu" ở thanh nút. Esc trong khung chi tiết → focus về dòng đang chọn | Cao (hộp thoại chung toàn app → thử Opex, Capex, HĐ, Kế hoạch, Cài đặt) |
| **G-2** Kiểm form tại chỗ + lỗi có hướng | H9, H5 | `ui.js`, `spend.js`, `api.js`, `components.css` | `uiFormValid(form)` dùng constraint validation: `focusout` và nút chính → `aria-invalid` + `.field-error` dưới ô, focus ô sai đầu; gọi trong `spOnce` cạnh `uiDatesValid`. 409: "…vừa được người khác sửa. Dữ liệu bạn nhập vẫn còn — chép phần cần giữ rồi mở bản mới." + nút "Mở bản mới nhất" trong `spMsg` | TB |
| **G-3** Xác nhận + hoàn tác | H1, H3 | `spend.js`, `spend_capex.js`, `spend_payment.js`, `spend_contract.js` | Sau lưu / gia hạn / ngừng / đợt / ghi nhận thanh toán: `spMsg('Đã … <mã>', true)` ở dòng trạng thái khung (không toast). "Đã ngừng OPX-… · Hoàn tác" → `reactivateOpex` (khi `spCan('approver')`); "Đã ghi nhận thanh toán đợt N · Hoàn tác" → `undoPaid`. Xoá vĩnh viễn giữ hộp xác nhận | TB |
| **G-4a** Thuật ngữ + ⓘ — Ngân sách | H2, H6, H10 | `spend.js`, `spend_capex.js`, `spend_plan.js`, `spend_import.js` | `title` giải thích → `uiInfo` / `data-tip` / `.field-help`; lý do nút khoá thành chữ cạnh nút; ⓘ cho Opex, Capex, FY, PO, "Ngày đưa vào dùng (go-live)", "tạo khoản Opex gia hạn", KPI Sắp hết hạn / Quá hạn (công thức khớp backend); rỗng nêu 2–3 bước + "Hướng dẫn" (`data-open-guide`); bỏ "vai trò của bạn" khỏi KPI (`spend.js:283`); Nhập Excel dùng `uiDropzone` | Thấp |
| **G-4b** Thuật ngữ + ⓘ — Hợp đồng & chứng từ | H2, H6, H10 | `spend_contract.js`, `spend_payment.js`, `payments.js`, `spend_proposal.js`, `spend_docs.js` | "Đã chốt (Final)" → "Bản chốt" + ⓘ; "NCC" trong câu → "nhà cung cấp"; "UNC" → "Số uỷ nhiệm chi (UNC)"; ⓘ "Đã trả / lịch", "Chưa đến bước thanh toán"; lý do khoá "Soạn tờ trình" thành chữ; rỗng Đợt nêu HĐ đã ký → lập lịch → đợt | Thấp (sau F-13) |
| **G-5** Bộ lọc nhớ được + một mô hình danh sách | H6, H4, H7 | `spend.js`, `spend_capex.js`, `payments.js`, `spend_report.js` | Bộ lọc vào hash (`uiSetHashParams` / `uiHashParams`) + `uiPref('spend.<trang>.filter')`; chip "Đang lọc: … ✕ Xoá lọc"; Opex dùng `uiListKeys` + `uiPaneOrDialog`, xoá bản chép; Báo cáo chi phí lọc ngay, ô tiền `data-money` | TB (giữ deep link `?code=`, `spend.js:13-36`) |
| **G-6** Tờ trình vào khung | H4 | `spend_proposal.js`, `modules.css` | Danh sách thành listbox + `uiListKeys`, chi tiết qua `uiPaneOrDialog`; dùng helper đầu khung D16 sau F-15 | TB (sau F-15) |

Thứ tự: G-1 → G-2 → G-3 (cùng `spend.js`, tuần tự) → G-4a; G-4b / G-6 sau F-13 / F-15; G-5 độc lập G-4b.

## 4. Task thêm để lên 40 (X-x, S-1 — Gate 1 trước khi code)

| ID | Nâng | File | Việc | Rủi ro |
|---|---|---|---|---|
| **X-1** Xoá trễ có Hoàn tác | H3, H5 | `ui.js`, `spend.js`, `spend_capex.js`, `spend_contract.js`, `spend_payment.js` (+1 dòng `spend_proposal.js`, `spend_docs.js`, `spend_plan.js`, lần gọi 2) | `uiDeferDelete({label, hide, restore, run, ms: 8000})`: sau "Đồng ý" ẩn dòng / đóng khung, vùng `hm-hint` (`role="status"`) hiện "Đã xoá OPX-… · **Hoàn tác** (8 giây)"; hết giờ mới gọi API; `pagehide` / đổi trang → gọi ngay `keepalive: true` (`api.js:57-61`); lỗi → hiện lại dòng. Hộp xác nhận chỉ giữ cho xoá kéo theo dữ liệu khác | TB |
| **X-2** Hoàn tác lần nhập Excel | H3, H5 | `spend/importer.py`, `routers/spend_import.py`, `spend_import.js`, test, `api_client.js` (gen) | `POST /api/spend/import/undo` (editor, cùng người nhập, ≤ 24 giờ) nhận mã từ kết quả commit; chỉ xoá mục chưa ai đụng (`row_version` ban đầu, không HĐ / đợt / file), một commit, audit `source=import-undo`; trả mã đã xoá + giữ lại kèm lý do. Test: nhập 3, sửa 1 → xoá 2, giữ 1 | Cao (Gate 2) |
| **X-3** Nháp tự động | H5, H3 | `ui.js`, `spend.js`, `spend_capex.js`, `spend_contract.js`, `spend_payment.js` | `uiDraft(form, key)`: `FormData` vào `localStorage` (`ico.draft.<userId>.<key>`, try/catch, ≤ 7 ngày, xoá khi lưu và khi đăng xuất) sau 1 s gõ; mở lại cùng key (`opex:new`, `opex:OPX-…@rowVersion`) → "Có bản nháp chưa lưu lúc 14:05 · Khôi phục · Bỏ". Có nháp thì G-1 không hỏi khi đóng | TB (lệch rowVersion → chỉ gợi ý) |
| **X-4a** Ràng buộc form Opex | H5 | `spend.js`, `ui.js` | NCC mới gần giống tên có sẵn (bỏ dấu, thường, bỏ "công ty / TNHH / CP / JSC") → "Tên mới. Có phải “…”? [Dùng tên này]"; ngày kết thúc trống → gợi ý start + 1 kỳ − 1 ngày, `min` = ngày bắt đầu; trước khi tạo tìm khoản cùng NCC + kỳ chồng (`api.spend.listOpex({q})`) → "Có thể trùng OPX-… · Mở · Vẫn tạo" | Thấp |
| **X-4b** Ràng buộc đợt + HĐ | H5 | `spend_payment.js`, `spend_contract.js` | % ↔ số tiền liên động, dòng "= 30.000.000 đ · tổng các đợt … / giá trị HĐ …", vượt → `aria-invalid` + chặn nút (`spend_payment.js:87-88`); số đã trả ≠ số đợt → hỏi ngay ô (`:59`); "Mã Opex / Capex" (`spend_contract.js:157`) kiểm khi rời ô | Thấp |
| **X-5** Lỗi máy chủ chỉ đúng ô | H9 | `spend/service.py`, `main.py`, `api.js`, `spend.js`, test | `_bad(msg, field=None)` thêm header `X-Error-Field` (detail vẫn chuỗi); `ApiError.field`; `spMsg(err)` gắn `aria-invalid` + `.field-error` + focus (cơ chế G-2). Handler `RequestValidationError` toàn app → "Tham số ‹tên› không hợp lệ: …" | TB (chạy toàn bộ pytest) |
| **X-6** Giữ việc khi lỗi | H9 | `spend.js`, `spend_import.js`, `spend_docs.js` | Bỏ `fileInput.value = ''` khi tải lỗi (`spend.js:500`), thêm "Thử lại", cả ô tải Hồ sơ chứng từ; nhập Excel: "Chỉ dòng lỗi" + link mục hướng dẫn cột. Không thêm file xuất | Thấp |
| **X-7** Phím tắt danh sách | H7, H6 | `ui.js`, `app.js`, `payments.js` + thuộc tính ở `spend*.js` | `/` → `[data-list-search]`; `c` → `[data-list-new]` (chỉ khi `spCan`); bỏ qua khi đang gõ / `dialog[open]`; thêm vào bảng phím (`app.js:204`) + `hm-hint`; Đợt thêm ô tìm (nội dung, mã HĐ, NCC). Không dùng `j k e h n ?` (`ui.js:79-87`) | Thấp |
| **X-8** Gần đây + thao tác Ctrl K | H7, H6 | `ui.js`, `entity.js`, `spend.js`, `spend_capex.js`, `spend_contract.js` | `uiRecentPush({type, code, label, href})` qua `uiPref('recent')` (≤ 10); Ctrl K ô trống hiện "Gần đây"; `PAL_ACTIONS` (`entity.js:607`) thêm Tạo dự án Capex, Thêm hợp đồng, Soạn tờ trình, Tải hồ sơ chứng từ, Nhập Excel Opex (lọc vai trò như `entity.js:626`). Không thêm báo giá | Thấp |
| **X-9** Chọn nhiều Opex | H7 | `routers/spend.py`, `spend/service.py`, `spend.js`, `modules.css`, test | `POST /api/spend/opex/bulk` (editor) `{items:[{code,rowVersion}] ≤ 100, set:{ownerName, ownerEmail, costCenterId, categoryId}}` — không sửa tiền / ngày / trạng thái; all-or-nothing, audit từng khoản, 409 nêu mã lệch. UI "Chọn nhiều", `x`, Shift + bấm; thanh "N khoản · tổng … · Đổi người phụ trách · Đổi trung tâm chi phí · Bỏ chọn" | Cao (Gate 2) |
| **X-10** Nhân bản + chế độ xem đã lưu | H7 | `spend.js`, `spend_capex.js`, `spend_contract.js` | "Nhân bản" trong menu ⋯ (D16) Opex / Capex: form điền sẵn, bỏ mã / ngày / file; chế độ xem đã lưu Opex / HĐ theo mẫu `spend_report.js:52,109` (`uiPref`) | Thấp (sau G-5, F-15) |
| **X-11** Kiểm kê phần tử | H8, H4 | `spend.js`, `spend_capex.js`, `payments.js`, `spend_plan.js`, `modules.css` | Ghi bảng "khối → câu hỏi nó trả lời" mỗi trang vào `.vibe/`; khối không trả lời "việc gì kế / bao nhiêu / còn thiếu gì" thì bỏ hoặc gập `<details>`. Ngay: bỏ lặp số ở Đợt, bỏ ô KPI "Năm tài chính hiện tại", Capex / Kế hoạch dùng `uiKpiStrip`. Ảnh trước / sau 1440 + 390 | Thấp |
| **X-12** Trợ giúp đúng trang, tìm được | H10 | `app.js`, `entity.js`, `docs/huong-dan-su-dung.md`, `tests/test_home.py`, `spend.js` | Mỗi trang Tài chính một `###` trùng `label` trang (Opex, Capex, Tờ trình, Hợp đồng, Đợt thanh toán, Hồ sơ chứng từ, Báo cáo chi phí, Ngân sách năm sau, Nhập Excel; nay rơi vào `huong-dan-su-dung.md:113,137`); `showGuide` thử `item.label` trước `entry.label`; Ctrl K tìm tiêu đề `##` / `###`; `spFlowHtml` (`spend.js:52`) ⓘ mỗi bước "Xong khi … · Vai trò: …"; `spMsg` lỗi 409 trạng thái / thiếu hồ sơ thêm "Xem hướng dẫn" | Thấp |
| **S-1** Spike lệnh ngược | H3 | chỉ đọc `routers/spend_*.py` | Liệt kê chuyển trạng thái có lệnh ngược (HĐ, tờ trình, kế hoạch, Capex); có thì thêm "Hoàn tác" vào G-3; không có thì **hỏi chủ sản phẩm**, không tự thêm chuyển trạng thái | — |

Thứ tự: S-1 → X-11 → X-5 → X-6 → X-4a / b → X-3 (sau G-1) → X-1 (sau G-3) → X-7, X-8 → X-12 → X-10 (sau G-5, F-15) → X-2, X-9 (Cao, Gate 2).
Chung file với G-x / F-x (`spend.js`, `spend_payment.js`, `spend_contract.js`) → chạy tuần tự.

## 5. Rủi ro đi ngược MASTER — tránh
- **Không toast** (MASTER §7 dòng 195): xác nhận và "Hoàn tác" ở dòng `role="status"` của khung / hộp thoại; sau xoá thì ở vùng `hm-hint` của danh sách, câu bắt đầu "Đã xoá …", focus về nút Hoàn tác.
- **ⓘ tiết chế**: chỉ thuật ngữ, chỉ số, lý do khoá; tối đa 1 ⓘ mỗi khối (H10 thích nhiều, H8 ghét nhiều).
- **Không dịch Opex / Capex** (MASTER dòng 133, 250), chỉ giải thích.
- **Dấu "Chưa lưu"**: chữ + token sẵn có, không màu / nền mới, không banner.
- **Trạng thái rỗng**: chữ + một nút chính, không minh hoạ / icon trang trí.
- **Phím tắt**: không chiếm `?`, `J` / `K`, `Ctrl K`, `n e h` (bộ chuyển phím toàn cục, `ui.js:79-87`) → dùng `c`, `/`, `x`; Esc trong khung chỉ trả focus.
- **Hỏi rời trang chỉ khi thật sự dirty**: hỏi thừa làm H7 / H8 tụt.
- **Xoá cứng ở backend**: xoá mềm thật (`deleted_at` trên 6 bảng) quá rộng → Deferred; X-1 xoá trễ 8 giây là xấp xỉ, người chấm khó tính có thể đòi "thùng rác".
- **"Soạn bằng AI" không dừng được** (`spend_proposal.js:186-193`): cần chạy nền như phân tích hồ sơ → Deferred; nếu không làm, ghi rõ trong hộp thoại "Không dừng được giữa chừng; khoảng 1–2 phút".
- **Yêu thích / ghim**: không làm (H8 tụt, trái tiết chế "Vận hành"); thay bằng "Gần đây" (X-8) + chế độ xem đã lưu (X-10).
- **Kết luận trên trang danh sách**: MASTER chỉ bắt buộc cho trang tổng quan / báo cáo (`pages/danh-sach.md:20`); danh sách = dải KPI `uiKpiStrip`, không thêm kết luận.
- **Nháp ở `localStorage`**: nháp không phải tuỳ chọn và chứa số tiền → không đẩy lên server mỗi lần gõ; ghi 1 dòng MASTER §7 khi làm X-3.
- **Dữ liệu demo**: demo không có Opex / đợt / hồ sơ (critique 06/12) → trước lần chấm nạp dữ liệu qua Nhập Excel mẫu; khi gọi `/impeccable critique` ghi phạm vi **không gồm** Giải pháp & báo giá.
- **Mức 4 là "mọi nơi"**: làm helper ở `ui.js` để `spend_admin.js`, `spend_renovation.js` cùng hưởng G-1 / X-3; làm riêng từng trang thì một chỗ sót là tụt về 3.
- Không thêm liên kết / hành động cho Giải pháp & báo giá.
