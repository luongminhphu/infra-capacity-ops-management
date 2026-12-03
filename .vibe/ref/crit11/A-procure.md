# Assessment A — Mua sắm (`#/procure`, `/quotes`, `/layouts`, `/proposals`, `/renovations`)

Ảnh chụp: `crit11/A3/procure*-{d,m}.png` (1440 × 900 và 390 × 844, theme sáng), `procure_quotes-dark.png`.
**Dữ liệu demo trống ở cả 5 tab** (0 NCC, 0 gói báo giá, 0 mẫu đã học, 0 tờ trình, 0 dự án), nên bài này chấm **trạng thái trống / lần dùng đầu**. Không trang nào cuộn ngang ở 390 px (scrollWidth = 390).

## Điểm heuristic (tổng 25 / 40)

| # | Heuristic | Điểm | Lý do một dòng |
|---|---|---|---|
| H1 | Trạng thái hệ thống | 2 | Tab đang mở rõ. Nhưng không có câu kết luận hay số tóm tắt nào, và ô “tự khớp không sửa tay” chỉ hiện “—” mà không nói vì sao. |
| H2 | Khớp với thực tế | 3 | Dùng đúng thuật ngữ nghề (NCC, Trước VAT, tờ trình, Capex / Opex). Còn lẫn “upload”, “sheet Summarize”, và cột “Tiền chính” mơ hồ. |
| H3 | Quyền kiểm soát | 3 | Tab là link, giữ được URL. Lối thoát khỏi trạng thái trống thì không đều: có tab có nút tạo, có tab không. |
| H4 | Nhất quán & chuẩn | 2 | Có bao nhiêu tab thì có bấy nhiêu kiểu trống: `uiEmpty` có icon (Báo giá), `uiEmptyRow` trong bảng (NCC, Mẫu), `<td class="empty-note">` viết tay (Dự án). Tiêu đề panel “Quản lý dự án — IT và cải tạo văn phòng” cũng khác tên tab. |
| H5 | Phòng lỗi | 3 | “Soạn tờ trình” bị khoá khi chưa có mẫu, kèm hộp giải thích. Không thấy thao tác nguy hiểm nào lộ ra. |
| H6 | Nhận ra hơn nhớ | 3 | Câu dẫn mỗi tab giải thích chức năng. Thông tin ở tab “Mẫu báo giá đã học” lại phụ thuộc việc người dùng nhớ nút “Xác nhận đã kiểm tra” nằm ở tab khác. |
| H7 | Linh hoạt & hiệu quả | 3 | J / K / Enter trong danh sách gói, Ctrl K toàn app. Bảng NCC không có list → detail như `pages/danh-sach.md` yêu cầu. |
| H8 | Thẩm mỹ & tối giản | 2 | Mỗi tab là một panel trắng nhỏ trên nền trống tới 900 px. Câu dẫn hai dòng lặp ý tiêu đề, không có chỗ nào để mắt bắt vào. |
| H9 | Nhận diện & phục hồi lỗi | 2 | Lời nhắn trống chỉ ra hướng đi (nhập Opex / Capex, upload báo giá) nhưng không có link hay nút dẫn tới đó. |
| H10 | Trợ giúp & tài liệu | 2 | Câu dẫn và hộp “insight” có ích. Ngoài nút ⓘ ở breadcrumb thì không có trợ giúp theo ngữ cảnh. Trên 390 px, lời nhắn trống bị cắt ngang nên đọc không hết. |

**Tải nhận thức:** trượt 3 / 8 mục (thứ bậc thị giác, cầu nối trí nhớ giữa các tab, công bố dần). Mức trung bình.

## Độ đặc thù của thiết kế
**Trung tính, đúng hệ thống, nhưng chưa có “điểm nhìn”.** Nét kẻ mảnh, một màu nhấn, nút chính xanh logo, số kiểu vi-VN: đều đúng infra-ops. Cái thiếu là nguyên tắc số 2 của MASTER, “kết luận trước”. Không tab nào mở bằng một câu như “3 gói đang chờ chấm · 1 tờ trình nháp”. Ngay cả khi có dữ liệu, Mua sắm vẫn là danh sách thuần, không trả lời được câu “việc mua sắm nào đang kẹt”.

## 3 điểm mạnh
1. Tab “Tờ trình” khoá nút có lý do: hộp `insight-box` nói rõ ai làm gì, ở đâu (Cài đặt → Chi phí & nhắc hạn → Tờ trình & AI). Người dùng không bị bỏ mặc với nút xám (`spend_proposal.js:33-35`).
2. Câu dẫn mỗi tab viết đúng nghiệp vụ và ngắn. Ví dụ ở tab Mẫu: “cách hiểu bảng được ghi nhớ cho NCC + dạng bảng” giải thích được cơ chế học.
3. Ở 390 px, hàng tab chuyển thành ô chọn “Mục”, trang không cuộn ngang, CTA chính (“Tạo gói báo giá”, “Dự án IT mới”) vẫn trong màn đầu.

## Vấn đề ưu tiên

### P1-1: Lời nhắn trống trong bảng bị cắt ở 390 px
- **Vị trí:** `frontend/js/views/spend_quote.js:85` (NCC), `spend_quote.js:669` (Mẫu đã học), `spend_renovation.js:67` (Dự án).
- **Người dùng thấy:** “Chưa có nhà cung cấp — NCC được tạo khi nhập Op…”. Lời nhắn nằm trong `<td colspan>` của bảng cuộn ngang nên bị cắt ở mép phải, muốn đọc nửa sau phải vuốt ngang.
- **Vì sao:** vi phạm MASTER §6 “Không cắt chữ thiết yếu”. Đây lại là câu duy nhất cho người dùng biết bước tiếp theo.
- **Sửa:** khi bảng không có dòng nào, không dựng `<table>` nữa mà dùng `uiEmpty(...)` bên ngoài vùng cuộn, giống tab So sánh báo giá. Một sửa ở helper `uiEmptyRow` (cho `position:sticky; left:0; white-space:normal` với độ rộng bằng khung) cũng chữa được cả 3 chỗ.
- **Lệnh:** `/impeccable harden` (trạng thái trống) → `/impeccable adapt`.

### P1-2: Ba kiểu trạng thái trống trong cùng một mục
- **Vị trí:** `spend_quote.js:181` (`uiEmpty` có icon), `spend_quote.js:85` / `:669` (`uiEmptyRow`), `spend_renovation.js:67` (`<td class="empty-note">` viết tay).
- **Người dùng thấy:** bấm qua 5 tab của cùng mục là gặp 3 kiểu “chưa có gì” khác nhau: có / không icon, nằm trong / ngoài khung bảng.
- **Vì sao:** H4. MASTER §7 có helper chung, và quy tắc 12 cấm viết bản riêng.
- **Sửa:** dự án dùng `uiEmptyRow` (hoặc `uiEmpty` như P1-1). Thống nhất một kiểu cho mọi bảng chưa có dòng.
- **Lệnh:** `/impeccable polish`.

### P1-3: Không tab nào có kết luận hay dải tóm tắt
- **Vị trí:** `spend_quote.js` (danh sách gói, NCC), `spend_renovation.js:55-70`.
- **Người dùng thấy:** panel mở thẳng vào bảng. Muốn biết “bao nhiêu gói đang chờ chấm, NCC nào sắp hết hợp đồng” thì phải đọc từng dòng.
- **Vì sao:** MASTER §1.2 / §6 “Khối kết luận”, `pages/danh-sach.md` “dải tóm tắt ≤ 3 số”. Persona số 3 trong PRODUCT.md cần quyết định chi phí có căn cứ.
- **Sửa:** tab So sánh báo giá và tab Dự án thêm `uiKpiStrip` 3 số (gói mở · chờ chấm · đã chọn NCC / dự án đang chạy · tổng tiền · vượt dự toán). Khi trống thì ẩn dải, không hiện các số 0.
- **Lệnh:** `/impeccable layout` → `/impeccable clarify`.

### P2-1: Ô “tự khớp không sửa tay” hiện “—” mà không giải thích
- **Vị trí:** `spend_quote.js:665`.
- **Người dùng thấy:** nhãn dài 41 ký tự, bên dưới chỉ có một gạch ngang.
- **Vì sao:** MASTER §6 yêu cầu nhãn khoảng ≤ 24 ký tự. Dấu “—” không cho biết lý do là chưa có dữ liệu hay đang lỗi.
- **Sửa:** đổi nhãn thành “Tỷ lệ tự khớp”, giải thích đưa vào `data-tip`. Khi chưa có mẫu thì ẩn ô hoặc ghi “Chưa có báo giá đã kiểm tra”.
- **Lệnh:** `/impeccable clarify`.

### P2-2: Tiêu đề panel khác tên tab, cột “Tiền chính” mơ hồ
- **Vị trí:** `spend_renovation.js:57`, `:66`.
- **Người dùng thấy:** tab ghi “Quản lý dự án”, tiêu đề panel ghi “Quản lý dự án — IT và cải tạo văn phòng”. Cột “Tiền chính” không nói là dự toán, thực chi hay đã duyệt.
- **Vì sao:** MASTER §6 yêu cầu một tính năng một tên. H2.
- **Sửa:** tiêu đề = tên tab, phần “IT và cải tạo văn phòng” chuyển xuống `panel-sub`. Cột ghi rõ “Tổng dự toán” hoặc “Thực chi”, kèm đơn vị (đ).
- **Lệnh:** `/impeccable clarify`.

## Vấn đề nhỏ
- Lời nhắn trống ở NCC và Dự án nói “được tạo khi nhập Opex…” / “bấm Nhập lịch sử” nhưng không có link hay nút tới đó (`spend_quote.js:85`).
- Chữ Anh lẫn trong giao diện: “upload báo giá”, “sheet Summarize”, “.docx” trong câu dẫn (MASTER §10).
- Toolbar Dự án có 4 nút ngang hàng (Nhóm chi phí · Nhập lịch sử · Dự án IT mới · Cải tạo mới) cộng 3 radio lọc, nhiều hơn mức ≤ 4 lựa chọn. Hai nút quản trị nên gom vào menu “…”.
- Ở 1440 px, tab So sánh báo giá vẫn hiện “0 gói · J K chuyển · Enter mở” khi danh sách trống. Gợi ý phím vô nghĩa khi không có gì để chuyển. Trên thiết bị cảm ứng thì đã ẩn (`marks.css:229`).
- Theme tối (`procure_quotes-dark.png`): không thấy lỗi tương phản.

## Cờ đỏ theo persona
- **Nhân sự mua sắm (persona 3, “Alex” dùng nhiều):** mở đầu ngày ở Mua sắm nhưng không thấy gói nào đang chờ mình chấm. Phải mở từng gói. Bảng NCC không có list → detail nên muốn xem hợp đồng của một NCC phải đổi mục.
- **Người dùng mới, lần đầu (“Jordan”):** cả 5 tab đều trống, chỉ 2 tab có nút bắt đầu. Ba tab còn lại (NCC, Mẫu đã học, Tờ trình) nói “sẽ có khi bạn làm việc khác” nhưng không dẫn tới việc đó. Thứ tự bắt đầu hợp lý (nhập Opex → tạo gói → chấm → tờ trình) không được nói ra ở đâu.
- **Kỹ sư trực trên điện thoại (390 px):** lời nhắn trống bị cắt (P1-1). Trên menu con, nhãn “Giải pháp & báo gi…” bị cắt ở dải ngang. Lỗi này ở shell, ngoài phạm vi mục này.
