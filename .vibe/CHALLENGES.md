# CHALLENGES — HM (Trang chủ / Inbox ↔ Sự cố)
Gate 1 (Fable 21/12): BLOCK → sửa plan.
- C-01 [Blocker] F1 "chưa ai nhận" Sự cố = status open → D1 chỉ tính acked, assign chỉ hiện tên. Accepted.
- C-02 [Blocker] F2 thiếu tên người nhận → D1b thêm ackedBy / assigneeName. Accepted.
- C-03 [Major] F3 dòng gộp không có incident; objects thiên vị dòng gộp → D1b dò qua members; D4 bỏ objects. Accepted.
- C-04 [Major] F4 Làm trước toàn Backup → một việc mỗi nguồn, toàn bộ việc mở, bấm xoá lọc. Accepted.
- C-05 [Major] F5 Giao cho tôi → D1 mine theo assignee sự cố. Accepted (ackedBy là tên hiển thị, không dùng để so).
- C-06 [Major] F6 sự cố đã đóng → bỏ qua. Accepted.
- C-07 [Minor] F7 bản sao 30 s → incidents.js xoá homeInboxShared + homeRefreshBadges. Accepted.
- C-08 [Minor] F8 chữ sót + trang-chu.md + huong-dan. Accepted.
- A1 cắt 300 dòng: Deferred (giới hạn có sẵn; "Hiện N / M" đã báo).
Gate 2 (Fable 21/12): PASS WITH CONCERNS.
- C-09 [Minor] F1 KeyError khi sự cố bị gộp giữa hai truy vấn → lọc `in inc_rows`. Fixed.
- C-10 [Minor] F2 thứ tự hiển thị ≠ thứ tự chọn → sắp mức → chưa ai nhận một lần trong `homeVisibleItems`. Fixed.
- C-11 [Minor] F3 dòng gộp có member resolved bị coi đã nhận → thứ tự open > resolved > acked. Fixed.
- C-12 [Minor] F4 Làm trước biến mất khi mức cao nhất đã nhận → lấy mức cao nhất còn việc chưa ai nhận. Fixed.
- C-13 [Minor] F5 Giao cho tôi bỏ sót dòng gộp (chỉ xét sự cố đại diện). Deferred: cần trả assignee mọi member.
- Q1 bấm Làm trước xoá lọc tạm, không lưu prefs: cố ý.
