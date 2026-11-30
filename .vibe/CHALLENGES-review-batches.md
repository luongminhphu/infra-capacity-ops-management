# Challenges — rà soát owner theo đợt

## Gate 1 vòng 1
- F1 [Blocker] tick tự mở kỳ trước khi chọn theo đợt → Accepted: `REVIEW_BATCHED` + ô khi mở tay (D6).
- F2 [Major] đổi UNIQUE review_notices mất ràng buộc → Accepted gián tiếp: bỏ hẳn đổi unique (đợt = kỳ con, D3).
- F3 [Major] item ảnh chụp cũ → Accepted: kỳ con dựng item lúc tạo đợt (D3).
- F4 [Major] dry-run gửi mọi đợt cùng lúc → Accepted: mỗi đợt xem trước / gửi riêng (D4).
- F5 [Major] hạn đợt / đóng kỳ còn hệ thống chưa hỏi → Accepted: hạn ≥ +8 ngày, kỳ mẹ không tự đóng theo hạn, nhóm "chưa vào đợt" (D4, D5).
- F6 [Major] cc / tổng sai trên nháp → Accepted: lọc trong inventory (D9).
- F7 [Minor] dấu nháp từ audit → Accepted có giới hạn (D9).
- F8 [Minor] ?batch rơi khi viết hash → hết đối tượng (link kỳ con giữ dạng cũ).
- F9 [Minor] rollback khi có kỳ theo đợt → Deferred: ghi PR.
- F10 [Minor] decide_by_date chỉ ghi → Accepted: không dùng thêm.
- Q1 → Accepted (kỳ con). Q2 → hết đối tượng (kỳ mẹ không có item, owner chỉ thấy item của đợt đã gửi). Q3 → owner hiện tại của hệ thống.
