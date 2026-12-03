# Critique A — Hệ thống & Owner (`#/owners`, `/unowned`, `/showback`, `/reclaim`)

Bằng chứng: `crit11/A2/owners*-{d,m}.png`, `i_owner_row.png` (hộp thoại hệ thống), `i_unowned_sel.png` (chọn nhiều), `dark_owners_showback.png`, `pair1.png` / `pair2.png` (390 px).
Dữ liệu demo: 2 hệ thống (cả hai chưa có owner), 206 VM, độ phủ owner 0 %, **chưa nhập đơn giá showback 2026** (mọi số tiền là 0 đ), 8 đề xuất thu hồi (đều là snapshot cũ).
Không cuộn ngang ở 390 px.

## Điểm heuristic (tổng 24 / 40)

| # | Heuristic | Điểm | Lý do |
|---|---|---|---|
| H1 | Hiển thị trạng thái hệ thống | 2 | Độ phủ 0 % và 206 VM chưa có owner hiện như số trung tính, không có trạng thái. Tab Chi phí hiện “0 đ” mà không báo là chưa có đơn giá. |
| H2 | Khớp với thế giới thực | 3 | “Owner · backup”, “Support”, “Mức quan trọng 1 — Rất quan trọng”, “Thu hồi tài nguyên” đều rõ. “Showback”, “front-end” để trong câu giải thích là chấp nhận được. |
| H3 | Kiểm soát và tự do | 3 | Hộp thoại có Đóng / Esc. Chọn nhiều có *Bỏ chọn*. *Xoá lọc* xuất hiện khi đang lọc. |
| H4 | Nhất quán | 2 | Chi tiết hệ thống mở bằng hộp thoại, trong khi MASTER §1.3 và trang Opex dùng khung danh sách → chi tiết. Ghi chú “chưa có đơn giá” có ở tab Thu hồi nhưng không có ở tab Chi phí. “Báo cáo Excel” đứng cạnh “Xuất Excel”. |
| H5 | Phòng lỗi | 3 | *Xoá* hệ thống bị chặn khi còn VM (title giải thích). Gán tay thắng gán tự động. Ô đơn giá không định dạng nghìn nên dễ gõ sai số 0. |
| H6 | Nhận biết thay vì nhớ | 2 | Tab Thu hồi bảo “Nhập đơn giá ở Chi phí theo hệ thống” nhưng không có link. Người dùng phải nhớ cần quyền “Chi phí admin”. |
| H7 | Linh hoạt / hiệu quả | 3 | Lọc nhiều giá trị, wildcard `x*`, “Chọn cả 198 VM khớp lọc”, nhập / xuất Excel cùng mẫu, nhân bản hệ thống. Rất tốt cho người dùng thành thạo. |
| H8 | Thẩm mỹ & tối giản | 2 | Thanh công cụ 7 nút cùng trọng lượng (ở 390 px xuống 4 dòng). Panel *Dòng chi phí* rỗng vẫn chiếm chỗ. Tab Chi phí có 4 KPI 0 đ. |
| H9 | Nhận ra và sửa lỗi | 2 | Lỗi tải đi qua `uiError`, nhưng trạng thái “thiếu đơn giá” không được nhận diện là lỗi cấu hình ở trang chính của nó. |
| H10 | Trợ giúp | 2 | `panel-sub` giải thích quy tắc (“gán tay luôn thắng”, “VM tắt chỉ tính disk”). Không có ⓘ cho độ phủ hay cách tính tiết kiệm. |

## Mức “riêng” của thiết kế

**Trung bình.** Trang dùng đúng các thành phần ICO: KPI strip, `uiTag` cho mức quan trọng, IP cạnh tên VM ở cả 3 bảng VM (quy tắc 9 đạt), multi-select có đếm, bulk bar. Nhưng trang **không có khối kết luận**: mở *Hệ thống & Owner* không biết ngay tình hình tốt hay xấu, dù số liệu (0 % owner) là một kết luận rất mạnh. Vì vậy trang giống một CRUD admin chung chung hơn là một “bàn xử lý”.

## 3 điểm mạnh

1. Gán hàng loạt ở *VM chưa có owner*: checkbox → bulk bar “2 VM đã chọn · Gán vào hệ thống · Chọn cả 198 VM khớp lọc · Bỏ chọn”. Có `aria-label` từng ô, `role="status"`. Đây là quy trình tốt nhất trong ba mục.
2. Hộp thoại hệ thống gom hồ sơ: tình trạng (THEO DÕI), SLA (AN TOÀN 100 %), backup, Sophos, sự cố, máy chủ / host / datastore bên dưới. Trạng thái đúng 4 mức, có glyph.
3. Tab Thu hồi hiện lý do cụ thể cho từng VM (“3 snapshot, cũ nhất 48 ngày, 57.3 GB”), có IP và hệ thống / owner, cộng chú thích cách tính ở cuối bảng.

## Vấn đề ưu tiên

### P1-1 Không có khối kết luận dù độ phủ owner là 0 %
- File: `frontend/js/views/owners.js:40-50` (`osKpis` chỉ có KPI) và `:70` (`osRender`).
- Người dùng thấy: 3 ô số trung tính “2 · 0 % · 206 VM”, không màu, không pill, không câu nào nói “Chưa VM nào có owner; 2 / 2 hệ thống chưa có owner”.
- Vì sao: MASTER §1.2 và §6 yêu cầu trang tổng quan mở bằng `uiVerdictBand`. Truy vết trách nhiệm là một trong 4 tiêu chí thành công (PRODUCT.md). 0 % lẽ ra là CẢNH BÁO / VƯỢT NGƯỠNG kèm việc tiếp theo.
- Sửa: thêm `uiVerdictBand` trên KPI. Mức tính theo độ phủ (ngưỡng đặt ở backend `coverage`). Câu: “206 / 206 VM chưa có owner — 2 hệ thống cần người nhận”. Hành động: “Gán owner cho 2 hệ thống” và “Gán 198 VM vào hệ thống”.
- Lệnh: `/impeccable layout` (hoặc `/impeccable onboard` cho trạng thái lần đầu).

### P1-2 Chi phí theo hệ thống hiện “0 đ” như số thật khi chưa có đơn giá
- File: `frontend/js/views/showback.js:112-113` (KPI), `:119-124` (form đơn giá ở cuối trang). So với `showback.js:186` (tab Thu hồi có `uiNote` báo `pricesMissing`).
- Người dùng thấy: “Tổng / tháng 0 đ · CPU + RAM 0 đ · Disk + backup 0 đ · License Windows 0 đ”, bảng Phân bổ toàn 0 đ, *Dòng chi phí* rỗng. Phải cuộn xuống cuối mới thấy form đơn giá toàn số 0.
- Vì sao: owner / lãnh đạo đọc ra “hạ tầng miễn phí”. Đây là số sai được trình bày như sự thật (Product Principle 2 và 3). Tab bên cạnh lại báo đúng nên hai tab không nhất quán.
- Sửa: khi `pricesMissing`, thay KPI bằng khối kết luận NA “Chưa có đơn giá năm 2026 — chưa tính được chi phí”, nút “Nhập đơn giá” (cuộn tới form) với người có quyền, nếu không có quyền thì ghi “Liên hệ Chi phí admin”. Ẩn *Dòng chi phí* khi rỗng. Backend `showback/service.py` đã có cờ (`pricesMissing` ở reclaim), dùng chung.
- Lệnh: `/impeccable harden` (trạng thái rỗng / thiếu cấu hình).

### P2-1 Chi tiết hệ thống mở hộp thoại, không theo khung danh sách → chi tiết
- File: `owners.js:288-333` (`osOpen` → `uiPanelDialog`).
- Người dùng thấy: hộp thoại 920 px che danh sách. Phần “VM của hệ thống (4)” nằm dưới nếp gấp của hộp thoại vì hồ sơ (`osProfileInto`, DR, showback, health score) được chèn lên trên. Muốn xem hệ thống kế tiếp phải đóng rồi mở lại.
- Vì sao: MASTER §1.3 “Danh sách → chi tiết, không rời trang” dùng `uiPaneOrDialog` + J / K, như Opex đang làm.
- Sửa: dùng `uiPaneOrDialog` / `uiListKeys` cho danh sách hệ thống. Đưa “VM của hệ thống” lên ngay sau thông tin owner.
- Lệnh: `/impeccable layout`.

### P2-2 Thanh công cụ 7 nút cùng trọng lượng, hai nút Excel dễ nhầm
- File: `owners.js:52-62` (`osHead`).
- Người dùng thấy: *Thêm hệ thống · Nhập Excel · Email rà soát · Báo cáo PDF · Báo cáo Excel · Xuất Excel · Tải lại*. Ở 390 px xếp thành 4 dòng trước ô tìm kiếm.
- Vì sao: vượt giới hạn 1 chính + 1–2 phụ (rubric). “Báo cáo Excel” và “Xuất Excel” khác nhau chỉ ở `title`, mà `title` không hiện trên điện thoại.
- Sửa: *Thêm hệ thống* là nút chính. Gom *Nhập Excel / Xuất Excel (mẫu nhập lại)* thành một menu “Excel”. Báo cáo PDF / Excel để ở menu “Báo cáo” (vẫn có ở Trung tâm báo cáo). Bỏ *Tải lại* (đã có *Đồng bộ ngay*).
- Lệnh: `/impeccable distill`.

### P2-3 Tab Thu hồi: ghi chú thiếu đơn giá dùng kiểu “trạng thái rỗng” và số không theo vi-VN
- File: `showback.js:186` (`uiNote`, class `empty-note` căn giữa, không viền), `backend/app/showback/reclaim.py:85` (`round(..., 1)} GB`).
- Người dùng thấy: một dòng chữ xám căn giữa trôi phía trên KPI, không có link. Cột lý do ghi “9.4 GB”, “57.3 GB” (dấu chấm thập phân).
- Sửa: dùng hộp ghi chú `--brand-tint` (hoặc pill NA) có link `#/owners/showback`. Định dạng bằng `vn_num` (“9,4 GB”).
- Lệnh: `/impeccable clarify` + `/impeccable typeset`.

## Vấn đề nhỏ

- KPI “VM có owner 0 %” dùng `<small>%</small>` tách đơn vị nên đọc thành “0 %” (đúng vi-VN), nhưng không có thanh hay tone. 0 % đáng một tone cảnh báo.
- “2 đang hoạt động” trong khi hệ thống 0 % owner. Nhãn “đang hoạt động” nghĩa mơ hồ (trạng thái vòng đời, không phải sức khoẻ).
- Bảng *VM chưa thuộc hệ thống* cuộn trong khung cố định, không có đầu bảng dính. Dòng “Hiện X / 198” chỉ có khi bị cắt.
- Ô lọc vCenter / Cluster (`uiMultiSelect`) cao khác ô select “Bật và tắt” bên cạnh. Kiểm lại căn hàng (MASTER §6).
- Nhãn đơn giá “GB disk netapp demo (đ)”, “GB disk pure demo (đ)” lấy nguyên tên mảng. Nên viết “GB disk · netapp demo”.
- Ô đơn giá không hiển thị dấu nghìn (`inputmode="numeric"`, giá trị thô) nên dễ gõ thừa hoặc thiếu số 0 cho VND.
- Câu gợi ý đơn giá “Opex hạ tầng năm 2026 0 đ / 12 + Capex 5 năm 0 đ / 60 = 0 đ / tháng…” vô nghĩa khi Opex = 0. Nên ẩn, hoặc ghi “Chưa có Opex hạ tầng để gợi ý”.
- Hộp thoại hệ thống: “Bỏ gán hết VM” là nút chữ đỏ đặt sát “Chuyển hết VM…” nên dễ bấm nhầm (cần kiểm có `uiConfirm`).
- Ở 390 px, bảng *Hệ thống* cắt cột Owner (“Chưa c…”) vào vùng cuộn. Cột quan trọng nhất của trang bị khuất.

## Cờ đỏ theo persona

- **Kỹ sư hạ tầng (Alex):** gán 198 VM rất nhanh. Nhưng để gán *owner* cho 2 hệ thống phải mở từng hộp thoại → *Sửa*. Không có “Gán owner” hàng loạt cho hệ thống.
- **Lãnh đạo IT (Jordan):** mở *Chi phí theo hệ thống* thấy toàn 0 đ, có thể báo cáo lên trên rằng showback không có chi phí. Không có gì trên trang cảnh báo.
- **System owner / người chỉ xem (không quyền Chi phí admin):** ô đơn giá bị `disabled` hiện “0”, ghi chú bảo “Quản trị Chi phí nhập đơn giá” nhưng không nói là ai hay liên hệ thế nào. Bị kẹt.
