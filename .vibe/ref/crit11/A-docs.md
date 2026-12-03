# Assessment A — Báo cáo (`#/docs`, `#/docs/archive`)

Ảnh: `/tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad/crit11/A4/docs-{d,m}.png`, `docs_archive-{d,m}.png`, `dark-docs.png` (1440×900, 390×844, theme sáng; tối spot-check).
Đo DOM: không cuộn ngang ở 390 px (scrollWidth = 390), không `input[type=date]`, không ô file gốc.

## Điểm heuristic (25/40)

| # | Heuristic | Điểm | Lý do một dòng |
|---|---|---|---|
| H1 | Trạng thái hệ thống | 2 | Chip nhóm có trạng thái active rõ, nhưng không có dấu hiệu "đang xuất / đã lưu vào kho" gần nút PDF; ô "Lưu vào kho" tách sang cột phải. |
| H2 | Khớp thế giới thực | 3 | Nhóm theo miền nghiệp vụ (Capacity, Backup & DR, Bằng chứng ISO), mô tả một câu; vài từ "compliance", "phát hiện" cần ngữ cảnh. |
| H3 | Kiểm soát & tự do | 3 | Chuyển nhóm / tab tự do, details đóng mở được; không có gì phá huỷ trên trang. |
| H4 | Nhất quán | 2 | Hai chỗ "Tuỳ chọn" cho cùng một báo cáo (ô trong thẻ + khung phải); kho gọi "Lưu vào kho" ở archive nhưng nhãn thật là "Lưu một bản mỗi PDF xuất ra vào Kho báo cáo". |
| H5 | Phòng lỗi | 3 | Phạm vi hiện ngay trên đầu; Tuỳ chọn gom trong details, ít chỗ nhập sai. |
| H6 | Nhận biết hơn nhớ | 2 | Tuỳ chọn cluster / host nằm ở khung phải (desktop) hoặc tận cuối trang (390 px), thẻ chỉ ghi "khung bên phải" — người dùng phải nhớ cầu nối. |
| H7 | Linh hoạt / hiệu quả | 3 | "Chọn nhiều" xuất nhiều báo cáo một lần, tuỳ chọn được ghi nhớ; chưa có tìm báo cáo theo tên. |
| H8 | Thẩm mỹ tối giản | 3 | Bố cục yên, một nút primary mỗi nhóm; 9 chip nhóm + 1 "Tất cả" = 10 lựa chọn ở một hàng là nhiều. |
| H9 | Phục hồi lỗi | 2 | Lỗi xuất dựa vào `uiError` chung; khi kho rỗng không chỉ nguyên nhân (công tắc kho mặc định tắt). |
| H10 | Trợ giúp | 2 | Có `ⓘ` ở tiêu đề và câu giải thích, nhưng phần giải thích kho là đoạn văn dài 5 dòng trong khung phụ. |

## Độ riêng của thiết kế
**Đạt mức "có hệ thống, ít cá tính"**: đúng token infra-ops (nền tĩnh, nét kẻ mảnh, một màu nhấn), chip có icon lucide, cấu trúc nhóm → thẻ → nút. Không giống template AI chung, nhưng trang là danh mục nút, không có tín hiệu "báo cáo nào vừa xuất / cần xuất tháng này" — đúng nguyên tắc *Kết luận trước* bị bỏ qua: trang mở không có câu kết luận.

## 3 điểm mạnh
1. Một nơi xuất mọi báo cáo, chia nhóm theo miền nghiệp vụ, ẩn nhóm theo module (`app.js::applyFeatures`) — giảm tải cho người trực.
2. Ở 390 px chip nhóm biến thành một `<select>` "Nhóm" (`reports.js:61-70`) thay vì 10 chip xuống 4 dòng — đúng MASTER §6.
3. Dark mode giữ tương phản tốt; nút PDF primary chuyển sang xanh nhạt `primary-dark` đúng token.

## Vấn đề ưu tiên

### P1 — Tuỳ chọn của một báo cáo bị tách làm hai chỗ (memory bridge)
- **Ở đâu**: `frontend/index.html:689-692` (thẻ ghi "Cluster / host và loại phát hiện: khung bên phải"), `index.html:1125-1126` (`rpt-side-opts`).
- **Người dùng thấy**: bấm "Tuỳ chọn" trong thẻ Báo cáo Vận hành chỉ thấy một phần; cluster / host nằm ở khung phải. Ở 390 px khung này nằm **sau** toàn bộ danh sách thẻ, cách nút PDF ~900 px.
- **Vì sao**: vi phạm "Co-locate the information" — chọn phạm vi và bấm xuất là một quyết định nhưng phải nhìn hai nơi; dễ xuất nhầm phạm vi.
- **Sửa**: đưa bộ chọn cluster / host / loại phát hiện vào chính `details.rpt-opts` của nhóm Capacity (hoặc một hàng phạm vi đầu nhóm), bỏ khung phải; khung phải chỉ giữ công tắc Kho.
- **Lệnh**: `/impeccable layout docs` rồi `/impeccable clarify`.

### P1 — Công tắc "Lưu vào kho" mặc định tắt, tách khỏi nút xuất, tên lệch giữa hai tab
- **Ở đâu**: `index.html:1122` (nhãn "Lưu một bản mỗi PDF xuất ra vào Kho báo cáo"), `js/views/archive.js:24` ("Bật “Lưu vào kho”"), `archive.js:32` (empty state).
- **Người dùng thấy**: tab Kho báo cáo rỗng "Chưa có báo cáo nào trong kho." không có hành động; hướng dẫn gọi một nhãn không tồn tại trên trang kia.
- **Vì sao**: Kho là bằng chứng kiểm toán (persona ISO 27001) — người dùng tưởng đã lưu nhưng không. MASTER §7 *Rỗng: icon + điều gì đang thiếu + một hành động*.
- **Sửa**: thống nhất một tên ("Lưu vào Kho báo cáo"); empty state thêm nút "Bật lưu vào kho" / "Mở Trung tâm báo cáo"; đặt chỉ báo nhỏ "Đang lưu vào kho" cạnh nút PDF khi bật.
- **Lệnh**: `/impeccable clarify archive`, `/impeccable onboard`.

### P2 — Không có khối kết luận / tín hiệu việc cần làm
- **Ở đâu**: `index.html:652` `#viewReports` mở thẳng vào "Nhóm báo cáo".
- **Thấy**: trưởng nhóm không biết báo cáo tháng đã gửi chưa, gói ISO kỳ này đã xuất chưa.
- **Sửa**: một dòng kết luận ngắn (`uiVerdict`) — "Báo cáo tháng 11 đã gửi · Gói ISO 2026-Q4 chưa xuất" + link.
- **Lệnh**: `/impeccable distill docs`.

### P2 — Chip nhóm: 10 lựa chọn, mặc định nhảy vào nhóm đầu thay vì "Tất cả"
- **Ở đâu**: `js/views/reports.js:146-147` chọn nhóm đầu tiên; chip "Tất cả" (`index.html:666`) mang class `active` trong markup nhưng bị ghi đè.
- **Thấy**: mở trang thấy chỉ Capacity; người mới tưởng chỉ có 4 báo cáo.
- **Sửa**: nhớ nhóm cuối (đã có `uiPref`) hoặc mặc định "Tất cả" với mục lục; bỏ `active` thừa trong markup.
- **Lệnh**: `/impeccable clarify`.

### P2 — Bảng Kho rỗng ở 390 px vẫn cuộn ngang 6 cột tiêu đề
- **Ở đâu**: `archive.js:32`; ảnh `docs_archive-m.png`.
- **Thấy**: hàng tiêu đề cụt "Dung…" + bóng cuộn, thân bảng chỉ có câu rỗng.
- **Sửa**: khi rỗng, render `uiEmpty` thay cả bảng; ở < 640 px dùng danh sách thẻ.
- **Lệnh**: `/impeccable adapt archive`.

## Lỗi nhỏ
- Ô "Tuỳ chọn" là hộp viền đứt 44 px cao kể cả khi đóng — trông như vùng thả file (`index.html:689`, `.rpt-opts`).
- Câu "Logo trang bìa: Cài đặt → Thương hiệu…" (`index.html:1163`) là chữ thường, không phải link.
- Đoạn mô tả Kho 5 dòng trong khung phụ (`index.html:1122-1124`) — dồn vào `ⓘ`.
- Console 401 khi vào `#/docs` lần đầu (tải trước khi phiên sẵn sàng) — không thấy trên giao diện nhưng nên kiểm.

## Persona red flags
- **Kỹ sư trực (Alex)**: cần "Excel VM cluster X" — phải đổi vCenter ở thanh trên, cuộn sang khung phải chọn cluster, quay lại thẻ: 3 vùng màn hình cho một lần xuất; không có ô tìm báo cáo.
- **Kiểm toán ISO 27001**: vào Kho báo cáo thấy rỗng, không biết vì công tắc tắt; không có nhãn ngày / phiên bản để chứng minh "bản đúng như lúc xuất" trước khi có dữ liệu.
- **Lãnh đạo IT (mobile)**: ở 390 px phải chọn nhóm qua select rồi cuộn qua mọi thẻ; không có lối tắt "Báo cáo tháng gần nhất".
