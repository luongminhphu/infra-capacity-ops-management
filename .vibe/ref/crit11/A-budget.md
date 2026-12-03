# Critique A — Ngân sách (`#/budget`, `/opex`, `/capex`, `/plan`)

Bằng chứng: `crit11/A2/budget*-{d,m}.png`, `i_opex_add.png` (form Thêm khoản), `i_plan_dialog.png` / `plan_full-d.png` (kế hoạch FY 2027 sau khi bấm *Lập kế hoạch*), `dark_budget.png`, `pair1.png` / `pair2.png` (390 px).
**Demo không có dữ liệu Opex / Capex**: các tab Tổng quan / Opex / Capex được đánh giá ở trạng thái lần đầu (rỗng). Ghi chú: khi đánh giá, bấm *Lập kế hoạch FY 2027* **đã tạo ngay một bản nháp kế hoạch FY 2027** trong DB demo (không có bước xác nhận). Bản nháp vẫn còn: thao tác xoá bị chặn bởi quyền.
Không cuộn ngang ở 390 px.

## Điểm heuristic (tổng 22 / 40)

| # | Heuristic | Điểm | Lý do |
|---|---|---|---|
| H1 | Hiển thị trạng thái hệ thống | 3 | Kế hoạch báo “Đã lập kế hoạch FY 2027: 2 dòng gợi ý từ Opex / Capex hiện có”. Có pill “Nháp”. Opex có “0 khoản · trang 1/1”. |
| H2 | Khớp với thế giới thực | 3 | Opex / Capex, năm tài chính, sau VAT, gia hạn, trần ngân sách, tờ trình đúng nghiệp vụ mua sắm. “Phạm vi Opex + Capex”, “Opex phát sinh từ Capex” hơi khó với người mới. |
| H3 | Kiểm soát và tự do | 2 | *Đặt lại*, *Xoá bộ lọc đã chọn*, *Huỷ* trên form. Nhưng *Lập kế hoạch* tạo bản ghi ngay, không có bước xem trước / huỷ. |
| H4 | Nhất quán | 2 | Tổng quan dùng KPI viết tay (không `uiKpiStrip`, số thiếu “đ”), native `<select multiple>`. Owners dùng `uiMultiSelect`. Chip lọc Opex tô đen đặc, khác chip xanh ở Kế hoạch. Tab “Ngân sách năm sau” nhưng tiêu đề “Kế hoạch ngân sách năm sau”. |
| H5 | Phòng lỗi | 2 | Form Opex có `*` bắt buộc, VAT mặc định 10, “Tự tính” năm tài chính / sau VAT, xoá có `uiConfirm`. Nhưng *Gửi duyệt* bấm được khi kế hoạch 0 đ, và ô tiền không có dấu nghìn khi gõ. |
| H6 | Nhận biết thay vì nhớ | 2 | Hướng dẫn “Giữ Ctrl / ⌘ để chọn nhiều” buộc người dùng nhớ thao tác ẩn. Câu rỗng Opex nói “Nhập Excel” nhưng nút chỉ là icon upload không nhãn. |
| H7 | Linh hoạt / hiệu quả | 3 | Bộ lọc đã lưu / dùng chung, J / K trên danh sách Opex, nhập Excel, xuất PDF / Excel, “Làm mới gợi ý”. |
| H8 | Thẩm mỹ & tối giản | 1 | Tổng quan: khung *Bộ lọc* 5 danh sách + 8 checkbox + 2 ngày + 2 tiền + lưu bộ lọc chiếm ~400 px (ở 390 px ~1.500 px) trước số đầu tiên. Kế hoạch: 11 chip lọc theo nguồn, phần lớn “(0)”. |
| H9 | Nhận ra và sửa lỗi | 2 | Lỗi đi qua `bpMsg` / `uiError`. Trạng thái rỗng chỉ nói “Không có dòng nào theo bộ lọc” mà không phân biệt “lọc quá hẹp” với “chưa có dữ liệu”. |
| H10 | Trợ giúp | 2 | `panel-sub` giải thích luồng kế hoạch rõ. Thiếu ⓘ cho “Opex phát sinh từ Capex”, “Trần ngân sách”. |

## Mức “riêng” của thiết kế

**Thấp ở Tổng quan, khá ở Opex / Kế hoạch.** Opex dùng đúng khung danh sách → chi tiết của ICO (danh sách trái, “Chọn một khoản ở danh sách bên trái”, J / K). Kế hoạch có KPI và bảng so sánh FY. Nhưng *Tổng quan ngân sách* là một form lọc kiểu “báo cáo truy vấn” những năm 2000 (native multi-select xám, hướng dẫn Ctrl / ⌘): người dùng đọc bộ lọc trước, kết luận sau. Điều này đảo ngược nguyên tắc *Kết luận trước* và lệch hẳn với các miền Vận hành / Quy hoạch.

## 3 điểm mạnh

1. Form *Thêm khoản Opex* tốt: nhãn ngắn có `*`, placeholder dạng ví dụ (“Vd: Gia hạn bảo hành 4 máy chủ Dell R750 cụm PROD”), “Tự tính” cho năm tài chính / sau VAT, ô ngày `dd/mm/yyyy` theo `uiDateUpgrade`, hai cột căn hàng.
2. Trạng thái lần đầu của *Ngân sách năm sau* sạch: một câu mô tả luồng (gợi ý → đề xuất → trần → duyệt → theo dõi) và một nút chính “Lập kế hoạch FY 2027”.
3. Kế hoạch tự gợi ý dòng từ Opex / Capex / bảo hành Dell, cột “FY 2026 ⇄ Kế hoạch ⇄ Thay đổi”, theo quý tài chính. Đây là đúng chỗ “nối vận hành với chi phí” của PRODUCT.md.

## Vấn đề ưu tiên

### P1-1 Tổng quan ngân sách: bộ lọc đứng trước kết luận, dùng `<select multiple>` + “Giữ Ctrl / ⌘”
- File: `frontend/js/views/spend_report.js:45` (`<select multiple size="4">`), `:57` (panel *Bộ lọc* + câu “Giữ Ctrl / ⌘…”), thứ tự render `:138-150` (KPI → headline).
- Người dùng thấy ở 1440 px: khung lọc ~400 px với 3 hộp danh sách xám (Nhà cung cấp, Trung tâm chi phí rỗng, không placeholder), 8 checkbox, 2 ô ngày, 2 ô tiền, rồi mới tới KPI. Ở 390 px phải cuộn ~1.500 px mới thấy số. Câu kết luận (“Tổng ngân sách theo bộ lọc: 0 đ (0 dòng).”) nằm sau KPI và dùng kiểu `panel-title`, không phải khối kết luận.
- Vì sao: native multi-select không chọn được nhiều mục trên điện thoại / màn cảm ứng (Ctrl / ⌘ không tồn tại). Đây là lỗi dùng được ở khổ 390 px (PRODUCT: điện thoại phải dùng được). Trái MASTER §6 (“không quá 3 select hiện cùng lúc”, khối kết luận dựng qua `uiVerdict`).
- Sửa: dòng lọc gọn ở trên gồm Năm tài chính (chip) và Phạm vi. Gom phần còn lại sau nút “Bộ lọc (n)” (`aria-expanded`), dùng `uiMultiSelect` như Owners. Đưa `r.headline` vào `uiVerdictBand` ở đầu trang, có việc cần làm tiếp (“Quyết định gia hạn N khoản”).
- Lệnh: `/impeccable layout` + `/impeccable adapt` (390 px).

### P1-2 Trạng thái lần đầu không dẫn tới việc nhập dữ liệu
- File: `spend_report.js:137` (`empty` = “Không có dòng nào theo bộ lọc.” cho mọi bảng), `spend.js:160` (nút nhập Excel chỉ có icon, `sr-only`), `spend.js:176`.
- Người dùng thấy: Tổng quan hiện 4 bảng rỗng cùng câu “Không có dòng nào theo bộ lọc” và 2 thanh FY xám, dù thật ra *chưa có dữ liệu nào*. Opex nói “hoặc ‘Nhập Excel’” nhưng không có nút nào mang chữ đó, chỉ có một ô icon mũi tên lên. (Capex thì có nút “Nhập Excel” đủ chữ, nên hai tab không nhất quán.)
- Vì sao: nhân sự chi phí mới (PRODUCT persona 3) không biết bắt đầu từ đâu. Tổng quan nên có trạng thái lần đầu riêng (“Chưa có Opex / Capex — Nhập từ Excel · Thêm khoản”).
- Sửa: khi tổng toàn kho = 0 (không phải chỉ theo bộ lọc), thay toàn bộ nội dung bằng một khối `uiEmpty` với 2 hành động. Nút nhập Opex hiện chữ “Nhập Excel” như Capex.
- Lệnh: `/impeccable onboard`.

### P2-1 “Lập kế hoạch FY …” tạo bản ghi ngay, “Gửi duyệt” bật khi kế hoạch 0 đ
- File: `frontend/js/views/spend_plan.js:44` (nút `data-bp-create`, không qua `uiConfirm`), `:63` (`can.submit` không xét tổng / số dòng).
- Người dùng thấy: một cú bấm sinh ngay “Kế hoạch ngân sách IT FY 2027 · Nháp · bản v1” với 2 dòng 0 đ. Nút chính kế tiếp là *Gửi duyệt* (nền xanh đặc) dù Kế hoạch / Thực tế / Opex kế hoạch đều 0 đ.
- Vì sao: nút chính dẫn tới gửi một kế hoạch rỗng cho người duyệt (phòng lỗi, H5). Tạo ngay không sai, nhưng nên có tham số đầu (% tăng giá, trần) trước khi sinh.
- Sửa: tắt *Gửi duyệt* khi tổng = 0 hoặc có dòng thiếu số tiền, kèm `title` / dòng trợ giúp lý do. Khi kế hoạch còn rỗng, đổi nút chính thành *Thêm đề xuất*.
- Lệnh: `/impeccable harden`.

### P2-2 Kế hoạch: 11 chip lọc theo nguồn, đa số “(0)”
- File: `spend_plan.js` (thanh chip nguồn trong *Các dòng kế hoạch*, ảnh `plan_full-d.png`).
- Người dùng thấy: “Tất cả (2) · Gia hạn (0) · Đã ghi nhận (0) · Dự án Capex (0) · Thay thế thiết bị (0) · Dùng tiếp thiết bị (0) · Bảo hành Dell (1) · Mở rộng ảo hoá (0) · License host mới (0) · Hết hỗ trợ ESXi / vCenter (1) · Mới đề xuất (0)”, xuống 2 dòng.
- Vì sao: vượt 4–7 lựa chọn (rubric). Chip 0 không lọc ra gì.
- Sửa: chỉ hiện chip có số > 0 (cộng “Tất cả”), còn lại để trong menu “Nguồn khác”.
- Lệnh: `/impeccable distill`.

### P2-3 KPI Tổng quan viết tay, số tiền thiếu đơn vị và tô màu theo 0
- File: `spend_report.js:140-143` (`kpi-cell` tay, `srShort` không có “đ”, `tone-ok` / `tone-bad` theo `soon`).
- Người dùng thấy: “FY 2026 **0** · Opex 0 · Capex 0” (không có “đ”, trong khi Opex / Capex / Kế hoạch ghi “0 đ”). “Opex hết hạn trong 12 tháng” ghi số 0 màu xanh lá như một trạng thái AN TOÀN không glyph.
- Vì sao: MASTER §3 nói trạng thái phải có glyph + nhãn, và `uiKpiStrip` là thành phần chung. Tiền VND phải có đơn vị nhất quán (`uiMoney`).
- Sửa: dùng `uiKpiStrip` với `status` (pill) thay vì tô màu số, và `uiMoney` cho tiền.
- Lệnh: `/impeccable polish`.

## Vấn đề nhỏ

- Chip “Cần theo dõi” ở Opex tô nền gần đen (`#111827`), không phải `--selected-bg` / xanh logo như chip *Tất cả (2)* ở Kế hoạch.
- Hàng chip Opex (Cần theo dõi · Sắp hết hạn · Quá hạn · Tất cả) gãy 2 dòng ở 1440 px vì nút upload + *Thêm khoản* chung hàng.
- Dòng gợi ý “J K chuyển” hiện cả ở 390 px, nơi không có bàn phím.
- Nút *Trước / Sau* hiện khi chỉ có 1 trang và 0 khoản.
- “Phạm vi: Opex + Capex” đặt trong bộ lọc. Đó là một chiều xem, nên là segmented control.
- Hộp “Nhà cung cấp”, “Trung tâm chi phí” rỗng, không có chữ “Chưa có nhà cung cấp”.
- “Năm tài chính hiện tại 2026 · Bắt đầu tháng 1 · vai trò của bạn: Quản trị”: thông tin vai trò lẫn vào ô KPI.
- “Opex kế hoạch 0 đ · Capex 0 đ · tăng giá gia hạn 0 đ (trước VAT)”: ô KPI dài 2 dòng, ý chồng nhau.
- Pill “Nháp” dùng glyph `circle-dashed` (NA) cho một trạng thái quy trình. MASTER §3 yêu cầu dùng `uiTag` trung tính.
- Tab “Ngân sách năm sau” ⇄ tiêu đề “Kế hoạch ngân sách năm sau” ⇄ nút “Lập kế hoạch”: nên thống nhất một tên (MASTER §6).

## Cờ đỏ theo persona

- **Nhân sự chi phí mới (Jordan):** mở *Ngân sách* thấy một form lọc khổng lồ và 4 bảng “Không có dòng nào theo bộ lọc”, nghĩ là mình lọc sai. Không có câu “bắt đầu bằng Nhập Excel”.
- **Trưởng phòng IT trên điện thoại (khi đi họp):** muốn xem nhanh tổng FY 2027 nhưng phải cuộn ~1.500 px qua bộ lọc. Không chọn được nhiều năm vì `<select multiple>` cần Ctrl / ⌘.
- **Người dùng bàn phím / trình đọc màn hình (Sam):** nút nhập Opex chỉ có icon (`sr-only` “Nhập Excel” thì ổn với trình đọc). Nhưng native multi-select 4 dòng đọc ra danh sách không có trạng thái “đã chọn” rõ ràng. Chip 0 thêm 9 điểm dừng Tab vô ích.
