# DT, Gate 1 (26/12): PASS WITH CONCERNS, không Blocker
- F1 [Major] dời bản cũ thiếu sang ngày / hệ thống khác → Accepted: phần thiếu chỉ được giữ khi ngày và hệ thống không đổi.
- F2 [Major] xoá ORM rồi insert Core trùng khoá → Accepted: `query.delete()` trước `put_back`. F3 [Major] hoàn tác xoá đè bản khác cùng id → Accepted: `op`, 409, audit `was`; không thêm khoá phiên bản.
- F4 RTO 0 của bản cũ → Accepted: một hàm `_gaps`. F5 0 chỉ là luật nhập → ghi HISTORY. F6 `keep` trước `add_drill` → Accepted.
# DT, Gate 2 (26/12): PASS WITH CONCERNS, không Blocker / Major
- F1 tab còn JS cũ lúc deploy → ghi trong PR (lấy lại được qua route hoàn tác, 24 giờ). F2 thiếu test quyền và hệ thống đã xoá → Accepted. F5 chữ "admin" trong tài liệu → Accepted.
- F3 bản giữ 24 giờ không gắn người → giữ: nút chỉ hiện trên thông báo, có audit. F4 biên bản chỉ kiểm "có chữ" → giữ, không đặt độ dài tối thiểu.
