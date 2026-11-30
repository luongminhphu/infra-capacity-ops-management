# Challenges — hồ sơ mua sắm năm sau
## Gate 1 vòng 1 (BLOCK → sửa plan)
- F1 [Blocker] báo giá giải pháp không có tỷ giá → Accepted: admin nhập tỷ giá lúc áp cấu hình chuẩn; thiếu → không giá (D2).
- F2 [Blocker] setting toàn cục ghi đè tham số năm → Accepted: chép vào params năm, annual / planning không đổi (D2).
- F3 [Major] host profile / đơn giá từ cấu hình → Accepted: chỉ `checked`, đủ CPU / RAM, chuẩn hoá một máy, tách license (D2).
- F4 [Major] khớp giá ILIKE → Accepted: khớp chặt model + đơn vị, không tự ghi, nút "Dùng giá này" (D3).
- F5 [Major] hồ sơ lệch kế hoạch đã duyệt → Accepted: snapshot `pushed` mở rộng, detail / plan_assets, bìa có mã / trạng thái (D1).
- F6 [Major] .docx toàn placeholder → Accepted: ánh xạ tất định, làm sau cùng (D6).
- F7 [Minor] tiêu chí BOM khớp → Accepted (D5). F8 [Minor] hồi quy price-history → Accepted (D3).
- Q1, Q2 → test trong M-03. Q3 → quyền xem = Chi phí viewer như price-history (D5). A1 → demo seed (D7).
- Gate 1 vòng 2 bỏ qua: mọi Blocker được xử lý bằng đúng hướng Fable đề xuất, không thêm thiết kế mới.

## Gate 2 M-01..M-03 (PASS WITH CONCERNS) → M-03b
- G1 [Major] replace nhân giá model chủ đạo cho mọi thiết bị → Accepted: giá theo từng model rồi cộng; thiếu một model → complete False. Q1 (giá model cũ vô nghĩa): thiết bị máy chủ dùng `unitPrice` cấu hình chuẩn của snapshot (complete), loại khác `price_for` theo model với `reference=True` (không use-price được) — ghi rõ "giá model hiện có, cần báo giá thay thế".
- G2 [Major] standardConfig sống sót khi sửa tay host → Accepted: lưu sockets / cores / ramGB / unitPrice vào standardConfig; `clean_inputs` bỏ standardConfig khi 4 tham số khác bản chép; dossier so `snap.profile` với cấu hình → khác thì cảnh báo, không dựng BOM.
- G3 [Major] extend chép logic nhóm sai + giá luôn rỗng → Accepted: danh sách thiết bị dùng một nguồn (`plan_assets` / `dc_assets.group_of`, `extend_serials`); extend = "Cần báo giá" (bỏ nhánh giá).
- G4 [Major] giá bảo hành không quy 1 năm → Accepted: quy theo tháng kỳ Opex (start..end) về 12 tháng; noteText ghi kỳ gốc; phần dư làm tròn dồn vào thiết bị cuối để tổng khớp.
- G5 [Major] price_for không tất định / trộn đơn vị / chiết khấu → Accepted: tie-break (báo giá được chọn của gói → giá thấp → id), truyền unit khi có, đơn vị khác nhau → reference; noteText "chưa trừ chiết khấu cấp báo giá".
- G6 [Minor] GET standard-config lộ giá → Accepted: chỉ `state` khi không có quyền Chi phí viewer.
- G7 [Minor] tỷ giá / standardConfig chưa validate → Accepted: tỷ giá 1.000–100.000, bắt ArithmeticError → 422; apply theo trần clean_inputs; ép kiểu khoá standardConfig.
- G8 [Minor] price_for ca biên + _bom lặp → Accepted: regex None an toàn, median làm tròn half-up, một hàm trong standard_config trả dòng + tổng cho dossier (không lặp, không truy vấn hai lần). Lọc "Power Edge" vs "PowerEdge": Deferred (ghi shortcut).
- G9 [Minor] use-price / seed / test → Accepted: client gửi `expectedAmountNet` → 409 khi lệch; noteText thay dòng "Giá theo …" cũ thay vì nối; solution.seed_demo transaction riêng + try; test thật build → use-price (capacity, warranty) + GET dossier.
- Q2 (đẩy lại cấu hình khác sau khi duyệt) → Deferred: cảnh báo lệch là đủ cho v1; ghi docs.
- A1, A2 → kiểm trong M-03b (đọc parser báo giá / mô hình Opex), ghi vào docstring.

## Gate 2 M-04..M-06 + B-07 (PASS WITH CONCERNS) → M-07
- H1 [Major] .docx "Sau VAT" = tổng cả kế hoạch → Accepted: `dossier.build` trả `totals.itemsNet / itemsGross / itemsCount` + `outsideNet / outsideGross` (renewal / committed); PDF, docx, web cùng đọc; test fixture có dòng renewal.
- H2 [Major] replace mất thiết bị khi không còn draft → Accepted: gợi ý replace sinh `planAssets` (như extend / warranty); dossier đọc thiết bị qua `bp._line_assets` cho replace / extend / warranty, bỏ `_devices` riêng; dòng cũ không có plan_assets ngoài draft → cảnh báo "danh sách thiết bị chỉ có ở bản nháp".
- H3 [Minor] Excel `.replace(",", ".")` → Accepted: dùng `pdf_kit.vn` / `money_vn`.
- H4 [Minor] spend_plan.js giữ hồ sơ cũ / ẩn nút Word / chỉ mẫu A / tên file → Accepted: nạp lại khi plan đổi; 404 Word hiện thông báo server; chọn mẫu A / B; tên file theo server.
- H5 [Minor] lặt vặt → Accepted: recipients_of một lần; không có mục chi phí → thêm bảng vào cuối intro + ghi chú; mục lý do bỏ qua phụ lục; use-price dòng không included → 409 đúng lý do; Phụ lục A tổng = cộng các dòng đã làm tròn (hoặc ghi "làm tròn"); A1 lọc ký tự điều khiển trước khi đưa vào docx. Viền nút primary nền tối 2,63:1 → Deferred (chữ trắng 6,59 đạt; viền không phải thành phần nhận biết bắt buộc).
- Q1 → H2 giải quyết bằng planAssets (đóng băng lúc làm mới kế hoạch).
