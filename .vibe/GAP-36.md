# GAP-36 — Tài chính: khoảng trống để `/impeccable critique` đạt ≥ 36/40

Nguồn: rubric `.claude/skills/impeccable/reference/critique-rubric.md` (Nielsen, mức 3 = "most / minor gaps", mức 4 = "every action / everywhere"),
critique 06/12 (spend-js, spend-docs) + 07/12 (08:15, 10:44, 13:15). Đọc code ngày 07/12/2026, chỉ đọc.
"KH" = đã có trong `.vibe/PLAN-finance-flow.md` PR2 (D10–D17, F-11a..F-16) — không đề xuất lại.

## 1. Điểm hiện tại → mục tiêu

| # | Tiêu chí | Nay | Đích | Lý do chọn |
|---|---|---|---|---|
| H1 | Trạng thái hệ thống | 3 | **4** | Rẻ: thêm "Đã …" sau mọi lưu + dấu "Chưa lưu"; D12/D15 (KH) lo phần còn lại |
| H2 | Khớp thực tế | 3 | **4** | Rẻ: thuật ngữ + ⓘ, không đổi logic |
| H3 | Kiểm soát / thoát | 3 | **4** | Một chỗ sửa ở `ui.js` (chặn đóng hộp thoại khi chưa lưu) + hoàn tác thao tác đảo được |
| H4 | Nhất quán | 2 | 3 | Opex dùng helper chung, tờ trình vào khung; D16 (KH) |
| H5 | Phòng lỗi | 2 | 3 | Kiểm form tại chỗ + chặn mất dữ liệu |
| H6 | Nhận ra hơn nhớ | 2 | **4** | Thay `title` bằng ⓘ / lý do hiện rõ, bộ lọc hiện + nhớ |
| H7 | Linh hoạt | 3 | 3 | Giữ (thao tác hàng loạt Opex: Deferred, tốn backend) |
| H8 | Tối giản | 2 | 3 | Phần lớn là F-15 (KH); thêm 2 điểm nhỏ |
| H9 | Khắc phục lỗi | 2 | **4** | Lỗi gắn trường + 409 giữ dữ liệu, có nút đi tiếp |
| H10 | Trợ giúp | 3 | **4** | Lối "Hướng dẫn" mỗi trang (đã có `data-open-guide`) + ⓘ + trạng thái rỗng nêu bước |
| | **Tổng** | **25** | **36** | |

## 2. Bằng chứng còn thiếu (file:dòng)

**H1**
- Lưu Opex / gia hạn / ngừng: đóng hộp thoại rồi mở lại chi tiết, không có dòng "Đã lưu…" (`spend.js:613-616`, `642-646`, `656-660`); lưu đợt (`spend_payment.js:131-134`) cũng im lặng. MASTER §7 (dòng 195) yêu cầu "Lưu" → "Đã lưu …".
- Form trong `#spDialog` không có dấu "Có thay đổi chưa lưu" (mẫu sẵn ở `solution.js:22-39`, Hồ sơ chứng từ có `dbIsDirty` nhưng không hiện ra — critique 06/12 H1).
- Khung đợt riêng, kết luận Hồ sơ chứng từ: **KH** (D15, D12).

**H2**
- Viết tắt / tiếng Anh không giải thích: "Final" 13 chỗ (`spend_contract.js:8,81,189,214,242`), "NCC" (`spend.js:273,295`, `spend_contract.js:44`, `payments.js:41`), "UNC" (`spend_payment.js:60`), "PO", "FY" 26 chỗ, "go-live" (`spend_capex.js:46,251,283-284`).
- Thuật ngữ nội bộ: "Nháp chưa sinh Opex — cần quyền Duyệt" (`spend_capex.js:52`), "Không sinh Opex" (`spend_capex.js:310`), "tự sinh Opex" (`spend_import.js:25`).
- MASTER (dòng 133, 250) giữ nguyên Opex / Capex → chỉ giải thích bằng ⓘ, không dịch.

**H3**
- `uiPanelDialog` (`ui.js:201-219`): Esc (sự kiện `cancel` của `<dialog>`), nút × và `data-sp-close` đóng ngay → mất toàn bộ form Opex 17 trường, Capex, hợp đồng, tờ trình, lịch đợt. Không có `beforeunload` / chặn đổi trang cho Tài chính (chỉ `solution.js:39`). Hồ sơ chứng từ chỉ hỏi khi đổi hồ sơ (`spend_docs.js:240`), không hỏi khi rời trang.
- Không có hoàn tác sau thao tác đảo được dù backend có lệnh ngược: ngừng ↔ `reactivateOpex` (`api_client.js:614`), ghi nhận thanh toán ↔ `undoPaid` (`spend_payment.js:140`).
- Bảng phím tắt hứa "Esc: Đóng hộp thoại / chi tiết" (`app.js:207`) nhưng khung chi tiết (pane) không xử lý Esc.

**H4**
- Opex chép lại `uiPaneOrDialog` (`spend.js:458-473`) và tự viết phím J/K không có Home / End (`spend.js:355-369`) thay vì `uiListKeys` như Capex / HĐ / Hồ sơ / Đợt (`spend_capex.js:108`, `spend_contract.js:137`, `spend_docs.js:94`, `payments.js:91`).
- Tờ trình mở chi tiết bằng hộp thoại (`spend_proposal.js:182`), chỉ Enter (`:52-55`), các trang khác là khung bên phải.
- Báo cáo chi phí phải bấm "Áp dụng" (`spend_report.js:106`), trang khác lọc ngay; ô số tiền lọc thiếu `data-money` (`spend_report.js:102-103`).
- Nhập Excel chọn file bằng `<label class="btn">` (`spend_import.js:28`), trái MASTER §6 (`uiDropzone`).
- Mẫu đầu khung, h2→h4, chip vỡ hàng: **KH** (D16, F-15).

**H5**
- Form `novalidate`, không kiểm trước khi gửi trừ ngày và serial (`spend.js:562-611`, `spOnce` chỉ gọi `uiDatesValid` `spend.js:388-393`). Có sẵn `uiRangeError` (`ui.js:359-366`, CSS `aria-invalid` `modules.css:927`, `.field-error` `components.css:157`) nhưng chỉ dùng ở `spend_contract.js:351,389`.
- Chặn mất dữ liệu khi đóng: xem H3.

**H6**
- Giải thích nằm trong `title` trên phần tử không nhận focus / nút khoá — trái MASTER §7 (dòng 198): `spend.js:299` ("Cần theo dõi = …" trên `<span>`), `spend_capex.js:251`, `spend_plan.js:64,69,71` (lý do khoá "Gửi duyệt" chỉ trong `title`), `spend_proposal.js:33` (khoá "Soạn tờ trình" vì chưa có mẫu). Tài chính **không có** `uiInfo` / `data-tip` nào.
- Bộ lọc Opex / Capex / HĐ / Đợt chỉ ở bộ nhớ (`spend.js:10`, `payments.js:6`): tải lại / mở link là mất; không có `uiPref` (chỉ Báo cáo chi phí có bộ lọc đã lưu `spend_report.js:52,109`).

**H8** — "vai trò của bạn: Quản trị" vẫn ở KPI Opex (`spend.js:283`); còn lại **KH** (F-15).

**H9**
- 409 mặc định: "Tải lại trang rồi làm lại" (`api.js:27`) → người dùng tải lại là mất form. Opex / Capex / đợt gửi `rowVersion` (`spend.js:612`, `spend_capex.js:274`, `spend_payment.js:130`) nhưng không có lối "mở bản mới, giữ chỗ đã gõ"; chỉ Kế hoạch có câu riêng (`spend_plan.js:246`).
- Lỗi từ máy chủ hiện ở `#spDialogMsg` cuối hộp thoại (`spend.js:379-385`), không chỉ ra trường, không đưa focus tới ô sai.

**H10**
- Hướng dẫn đã mở đúng mục theo trang (`app.js:252-262`) nhưng chỉ qua nút ở vỏ app / phím `?`; trang Tài chính không có lối "Hướng dẫn trang này".
- Trạng thái rỗng thiếu bước: Opex / Capex / HĐ chỉ "Bấm Thêm…" (`spend.js:308`, `spend_capex.js:73`, `spend_contract.js:72`); Đợt thanh toán dẫn sang trang HĐ cũng rỗng (`payments.js:58,61`).
- ⓘ cho chỉ số KPI / trạng thái (Sắp hết hạn = ngưỡng nhắc, Quá hạn chưa xử lý, Đã trả / lịch) chưa có.

## 3. Task đề xuất (mỗi task một lần gọi coder)

| ID | Tiêu chí | File | Việc | Rủi ro |
|---|---|---|---|---|
| **G-1** Chặn mất dữ liệu | H3, H5, H1 | `ui.js`, `spend_docs.js`, `modules.css` | Đưa mẫu `solTrackDirty` / `solMayLeave` (`solution.js:22-39`) thành helper chung `uiTrackDirty(root)` / `uiMayLeave()` trong `ui.js` (không sửa `solution.js` lần này). `uiPanelDialog`: theo dõi `input`/`change` trong `#spDialogBody`; `cancel` (Esc), ×, `data-sp-close` → `uiConfirm('Có thay đổi chưa lưu. Bỏ các thay đổi này?', {okLabel:'Bỏ thay đổi'})`; đặt lại cờ khi mở hộp thoại mới / lưu thành công; một `beforeunload` chung đọc cờ + `dbIsDirty()`. Hiện "Có thay đổi chưa lưu" ở thanh nút (chữ, không chỉ màu). Esc trong khung chi tiết → trả focus về dòng đang chọn của listbox | Cao (hộp thoại dùng chung toàn app → test tay Opex, Capex, HĐ, Kế hoạch, Cài đặt) |
| **G-2** Kiểm form tại chỗ + lỗi có hướng | H9, H5 | `ui.js`, `spend.js`, `api.js`, `components.css` | `uiFormValid(form)` dùng constraint validation sẵn có: trên `focusout` và khi bấm nút chính → `aria-invalid` + `.field-error` dưới ô ("Nhập Nội dung dịch vụ", "VAT từ 0 đến 100 %"), focus ô sai đầu tiên; gọi trong `spOnce` cạnh `uiDatesValid` (một chỗ cho mọi form Tài chính). Đổi câu 409 ở `api.js` thành "…vừa được người khác sửa. Dữ liệu bạn nhập vẫn còn — chép phần cần giữ rồi mở bản mới." và `spMsg` thêm nút "Mở bản mới nhất" (mở chi tiết ở khung, giữ hộp thoại) khi `err.status === 409` | TB |
| **G-3** Xác nhận + hoàn tác | H1, H3 | `spend.js`, `spend_capex.js`, `spend_payment.js`, `spend_contract.js` | Sau mỗi lưu / gia hạn / ngừng / thêm-sửa đợt / ghi nhận thanh toán: `spMsg('Đã … <mã>', true)` ở dòng trạng thái của khung (MASTER §7, không toast). Thao tác đảo được thêm nút trong cùng dòng: "Đã ngừng OPX-… · Hoàn tác" → `reactivateOpex` (chỉ khi `spCan('approver')`), "Đã ghi nhận thanh toán đợt N · Hoàn tác" → `undoPaid`. Xoá vĩnh viễn giữ hộp xác nhận (không hứa hoàn tác) | TB |
| **G-4a** Thuật ngữ + ⓘ — Ngân sách | H2, H6, H10 | `spend.js`, `spend_capex.js`, `spend_plan.js`, `spend_import.js` | Thay mọi `title` giải thích bằng `uiInfo` / `data-tip` hoặc `.field-help`; lý do nút khoá hiện thành chữ cạnh nút (`spend_plan.js:64`). ⓘ cho: Opex, Capex, FY, PO, go-live → "Ngày đưa vào dùng (go-live)", "sinh Opex" → "tạo khoản Opex gia hạn", KPI Sắp hết hạn / Quá hạn (công thức + ngưỡng, khớp backend). Trạng thái rỗng nêu 2–3 bước + nút "Hướng dẫn" (`data-open-guide`). Bỏ "vai trò của bạn" khỏi KPI (`spend.js:283`). Nhập Excel dùng `uiDropzone` | Thấp |
| **G-4b** Thuật ngữ + ⓘ — Hợp đồng & chứng từ | H2, H6, H10 | `spend_contract.js`, `spend_payment.js`, `payments.js`, `spend_proposal.js`, `spend_docs.js` | Như G-4a: "Đã chốt (Final)" → "Bản chốt" + ⓘ một lần; "NCC" trong câu chạy → "nhà cung cấp" (giữ trong ô hẹp kèm ⓘ ở tiêu đề), "UNC" → "Số uỷ nhiệm chi (UNC)"; ⓘ cho "Đã trả / lịch", "Chưa đến bước thanh toán"; lý do khoá "Soạn tờ trình" hiện chữ (`spend_proposal.js:33`); rỗng Đợt thanh toán nêu chuỗi HĐ đã ký → lập lịch → đợt | Thấp (tránh đụng file F-13 đang sửa: làm sau F-13) |
| **G-5** Bộ lọc nhớ được + một mô hình danh sách | H6, H4, H7 | `spend.js`, `spend_capex.js`, `payments.js`, `spend_report.js` | Bộ lọc / chế độ xem ghi vào hash (`uiSetHashParams`, `uiHashParams`) + `uiPref('spend.<trang>.filter')`; chip "Đang lọc: … ✕ Xoá lọc". Opex dùng `uiListKeys` + `uiPaneOrDialog`, xoá bản chép `spend.js:355-369`, `458-473`. Báo cáo chi phí lọc ngay (bỏ "Áp dụng" hoặc giữ nhưng hiện "Đang hiển thị theo bộ lọc cũ"), ô số tiền `data-money` | TB (deep link `?code=` đang có, `spend.js:13-36` — giữ hành vi) |
| **G-6** Tờ trình vào khung | H4 | `spend_proposal.js`, `modules.css` | Danh sách tờ trình thành listbox + `uiListKeys`, chi tiết qua `uiPaneOrDialog` như HĐ; dùng helper đầu khung của D16 khi F-15 xong | TB (sau F-15) |

Thứ tự: G-1 → G-2 → G-3 (cùng `spend.js`, chạy tuần tự) → G-4a; G-4b / G-6 sau F-13 / F-15; G-5 độc lập với G-4b.
Gợi ý ngoài code: critique 06/12 ghi demo **không có dữ liệu** Opex / đợt / hồ sơ → đánh giá phần có dữ liệu qua code. Trước lần critique tới nên tạo sẵn vài khoản / HĐ / đợt / hồ sơ trên demo (tay hoặc Nhập Excel mẫu) để người chấm thấy trạng thái đầy.

## 4. Rủi ro đi ngược MASTER — tránh

- **Không toast**: MASTER §7 (dòng 195) "không có toast chung" → xác nhận và "Hoàn tác" nằm trong dòng `role="status"` của khung / hộp thoại.
- **ⓘ tiết chế**: chỉ cho thuật ngữ, chỉ số, lý do khoá; không gắn mọi nhãn (trang "Vận hành" giữ tiết chế, H8 sẽ tụt).
- **Không dịch Opex / Capex** (MASTER dòng 133, 250) — chỉ giải thích.
- **Dấu "Chưa lưu"**: chữ + token sẵn có, không thêm màu / nền mới, không banner.
- **Trạng thái rỗng**: chữ + một nút chính, không minh hoạ / icon trang trí.
- **Phím tắt mới**: không chiếm `?`, `J`/`K`, `Ctrl K`; Esc trong khung chỉ trả focus, không xoá chọn.
- **Hộp xác nhận rời trang**: chỉ khi thật sự có thay đổi (cờ dirty), không hỏi khi chỉ mở rồi đóng — hỏi thừa làm H7 / H8 tụt.
- Không thêm liên kết / hành động cho Giải pháp & báo giá (`spend_quote.js`, `solution.js`).
