# Critique A — "Cấu hình & bản vá" (#/security, #/security/lifecycle)

Ảnh: `crit11/A1/security-{d,m}.png`, `security_lifecycle-{d,m}.png`, `dark_security.png`, crop `crop_vmsa.png`, `crop_eogs.png`, `lc_m1.png`.
Dữ liệu DEMO, 1440×900 + 390×844, theme sáng (tối kiểm nhanh: ổn, tương phản giữ được).

## Điểm heuristic (tổng 26/40)

| # | Heuristic | Điểm | Lý do |
|---|---|---|---|
| H1 | Trạng thái hệ thống | 3 | "Dữ liệu cập nhật 20:00 02-12 · 2 nguồn", KPI "Chứng chỉ chưa đọc được 0 · đọc lúc …"; nhưng badge menu "Cấu hình & bản vá 38" không khớp số nào trên trang (74 lệch / 8 cảnh báo / 40 quá hạn vá). |
| H2 | Khớp thực tế | 2 | Tên quy tắc là trạng thái mong muốn ("ESXi Shell tắt", "SSH trên ESXi tắt") đứng cạnh chi tiết "đang chạy" → đọc thành điều ngược lại; cột "Còn (ngày)" hiện "-427". |
| H3 | Kiểm soát | 3 | Lọc + tìm rõ, "Bỏ ngoại lệ" / "Xoá" / nhập Excel có `uiConfirm`. |
| H4 | Nhất quán | 2 | KPI tab Lệch cấu hình tô màu ô có vấn đề, tab Vòng đời thì không dù kết luận VƯỢT NGƯỠNG; bảng VMSA có 2 pill VƯỢT NGƯỠNG mỗi dòng. |
| H5 | Phòng lỗi | 3 | Xác nhận trước khi thay bảng / xoá dòng; "Chấp nhận có hạn" mặc định +3 tháng. |
| H6 | Nhận ra hơn nhớ | 3 | ⓘ trên KPI giải thích ngưỡng; mã CFG- dưới pill. |
| H7 | Linh hoạt | 2 | Không lọc theo mức, không chọn nhiều để chấp nhận ngoại lệ hàng loạt (74 dòng, mỗi dòng một nút). |
| H8 | Tối giản | 3 | Khối kết luận + 1 KPI strip + bảng; tab Vòng đời dài 3.330 px, 5 bảng nối tiếp. |
| H9 | Phục hồi lỗi | 2 | Lỗi nạp hiện `uiError`, nhưng chứng chỉ lỗi chỉ in `c.error` thô dạng chữ phụ, không nói cách sửa. |
| H10 | Trợ giúp | 3 | Panel-sub nêu rõ chỉ đọc, CVSS → hạn vá; ⓘ đủ. |

## AI-slop / độ đặc thù thiết kế
**Không phải slop.** Trang mang ngữ cảnh rất cụ thể (EoGS, VMSA, build → đã vá, CFG-mã FNV, "ICO không tải gì từ Internet"), dùng đúng hệ 4 mức glyph + nhãn, khối kết luận một câu. Điểm trừ là cảm giác "báo cáo dán thành trang" ở tab Vòng đời: 5 bảng cùng trọng lượng, không phân cấp.

## 3 điểm mạnh
1. Kết luận đúng mẫu MASTER: "74 lệch cấu hình so với baseline, 8 ở mức cảnh báo." + ý "Nhiều nhất: VMware Tools cập nhật (28 mục)" — người trực biết ngay việc lớn nhất.
2. Mỗi dòng lệch có hành động ngay tại chỗ ("Chấp nhận có hạn") và đối tượng là link thẻ entity (host/cluster + vCenter).
3. Bảo đảm chỉ đọc được nói thẳng trên giao diện (TLS handshake, bảng EoGS/VMSA nhập tay) — tăng niềm tin đội vận hành.

## Vấn đề ưu tiên

**[P1] Tên quy tắc đọc thành trạng thái ngược**
- Ở đâu: `frontend/js/views/config_audit.js:52` (`<td>${esc(f.label)}</td>`), nhãn đến từ `baseline/rules.py`.
- Người dùng thấy: dòng CẢNH BÁO "ESXi Shell tắt" — chi tiết "đang chạy, khởi động: off"; "NTP có server và ntpd chạy" — chi tiết "0 server, ntpd không chạy".
- Vì sao quan trọng: người trực lướt cột "Quy tắc" sẽ hiểu là shell đang tắt (an toàn) — sai ý nghĩa ngay ở cột đọc đầu tiên.
- Sửa: đổi tiêu đề cột thành "Kỳ vọng" hoặc viết nhãn dạng lệch ("ESXi Shell đang bật"); cột chi tiết bắt đầu bằng "Thực tế:".
- Lệnh: `/impeccable clarify`

**[P1] Bảng VMSA bị cắt pill ở 1440 px và lặp trạng thái**
- Ở đâu: `lifecycle.js:62-65` (cột "Hạn vá" thêm `uiPill('crit','VƯỢT NGƯỠNG')`).
- Thấy: cột cuối hiện "01/10/2024 [⊗ VƯỢT NG" bị cắt (crop_vmsa.png); cột Mức đầu dòng đã là VƯỢT NGƯỠNG.
- Vì sao: vi phạm MASTER §6 "không cắt chữ thiết yếu", và nói trạng thái hai lần trên một dòng.
- Sửa: bỏ pill ở cột Hạn vá, thay bằng chữ "quá N ngày" (mực); cho bảng `min-width` hợp lý hoặc ẩn bớt cột build ở màn hẹp.
- Lệnh: `/impeccable layout`

**[P1] Ở 390 px bảng lệch chỉ còn "Mức · mã" + "Quy tắc" — mất đối tượng**
- Ở đâu: `config_audit.js:71` (bảng 5 cột trong `.table-scroll`), tương tự `lifecycle.js:29`.
- Thấy: 8 dòng "ESXi Shell tắt"/"SSH trên ESXi tắt" lặp mà không biết host nào; tên host ở bảng Vòng đời bị cắt giữa chữ "vc1-PROD-CLUSTER-B-esx0".
- Vì sao: PRODUCT.md — điện thoại dùng khi trực; dòng không có đối tượng là dòng vô dụng.
- Sửa: < 640 px chuyển dòng bảng thành thẻ 2 dòng (pill + đối tượng / quy tắc + chi tiết), hoặc gộp Đối tượng vào cột Quy tắc.
- Lệnh: `/impeccable adapt`

**[P1] "40 VMSA quá hạn vá" — danh từ sai đơn vị đếm**
- Ở đâu: `lifecycle.js:50-52` (verdict) và KPI `lifecycle.js:84`.
- Thấy: kết luận "40 VMSA quá hạn vá", nhưng Bảng VMSA chỉ có 4 bản tin; 40 là cặp đối tượng × VMSA (KPI phụ "28 đối tượng").
- Vì sao: lãnh đạo đọc câu đầu là đủ — con số phóng đại 10× số bản tin; MASTER §6 "cùng một đối tượng đếm theo hai cách thì ghi rõ danh từ".
- Sửa: "28 host / vCenter thiếu bản vá quá hạn (4 VMSA)"; KPI ghi "Lượt thiếu vá".
- Lệnh: `/impeccable clarify`

**[P2] KPI Vòng đời không tô ô có vấn đề**
- Ở đâu: `lifecycle.js:83-88` — `uiKpiStrip` không truyền `status`.
- Thấy: kết luận VƯỢT NGƯỠNG đỏ, nhưng ô "Hết / sắp hết hỗ trợ 16", "Quá hạn vá 40" trung tính; tab bên cạnh ô "Lệch 74" có viền cam + pill.
- Sửa: truyền `status` theo mức tệ nhất của từng khối (MASTER §7 KPI).
- Lệnh: `/impeccable polish`

**[P2] "Còn (ngày) -427"**
- Ở đâu: `lifecycle.js:61`.
- Thấy: 11 dòng "-427".
- Sửa: "đã quá 427 ngày" khi âm.
- Lệnh: `/impeccable clarify`

**[P2] Ghi chú bảng EoGS bị cắt "Mẫu demo — thay bằng b"**
- Ở đâu: `lifecycle.js:72`, bảng trong cột `sr-two`.
- Sửa: cho ghi chú xuống dòng (MASTER §6 không cắt chữ), bỏ cột xoá rỗng khi không admin.
- Lệnh: `/impeccable layout`

## Vấn đề nhỏ
- Cột hành động không có tiêu đề (`config_audit.js:71`, `<th></th>`) — trình đọc màn hình đọc cột trống.
- Nút "Xoá" mọi dòng có cùng `aria-label="Xoá dòng"` (`lifecycle.js:70`) — không nói xoá dòng nào.
- Bảng thiếu `<caption>` (MASTER §7 Bảng) ở cả hai file.
- "Cảnh báo 8" trong KPI cộng cả bad + crit nhưng nhãn chỉ nói "Cảnh báo".
- "Issuer" — tiêu đề cột tiếng Anh (MASTER §10), nên "Bên cấp".
- Kết luận Vòng đời dài 3 dòng ở 28 px; ý phụ chỉ 1 dòng — mất cân đối cột phải.
- Ô "Host · VM đã đọc 26 · 206" lặp đúng thông tin dòng meta trên khối kết luận ("26 host · 206 VM đã đọc") — MASTER "không nói số hai lần".
- Ngày dạng "20:00 02-12" ở dòng cập nhật khác "14/12/2026" trong bảng.

## Persona
- **Alex (kỹ sư trực, power user):** muốn chấp nhận ngoại lệ cho 28 lệch "VMware Tools cập nhật" — phải bấm 28 lần, mỗi lần một hộp thoại; không lọc theo mức (chỉ theo quy tắc); không phím tắt J/K như khung danh sách → chi tiết của MASTER.
- **Sam (bàn phím / trình đọc màn hình):** cột hành động không tên, "Xoá dòng" ×4 không phân biệt, pill bị cắt ở cột Hạn vá đọc thành "VƯỢT NG".
- **Casey (trực bằng điện thoại):** bảng lệch mất cột Đối tượng, tên host bị cắt; KPI 5 ô chiếm gần một màn hình trước khi tới bảng.
