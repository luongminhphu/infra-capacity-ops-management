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
