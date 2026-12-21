# CHALLENGES — RK (gọn trang Sơ đồ & tủ)
Gate 2 (Fable, 21/12): PASS WITH CONCERNS.
- F1 [Major] ô Chỗ giữ ghép `expiring` (gồm quá hạn) với `reservations` (chỉ còn hạn) → Accepted: dòng phụ "N chỗ còn hạn".
- F2 [Minor] câu kết luận dài → Accepted: lỗi vị trí chỉ ghi "N lỗi vị trí U"; "Còn N rack khác…" sang ý phụ của kết luận.
- F3 [Minor] "Thêm N rack" đọc như mệnh lệnh, "Tủ Rack A01" → Accepted: "Còn N rack khác…", bỏ tiền tố "Tủ".
- F4 [Minor] `uiLevelWord` có sẵn, điều kiện chết ô lỗi phần cứng → Accepted.
- F5 [Minor] hai nút ⋯ cùng nhãn → Accepted: `uiMoreMenu(items, label)` ở ui.js. Trả focus sau khi chọn mục mở hộp thoại → Deferred (mẫu dùng chung 6 nơi, cần kiểm riêng).
- F6 [Minor] hướng dẫn chi tiết → Accepted: mục *Đầu trang* ở Rack & điện.
- Q1 menu ở 390 px: đo trong DEMO, hai menu nằm gọn (152–332 / 171–351 px), không tràn.
