# VC-5, Gate 1 (26/12): BLOCK → sửa kế hoạch
- F1 [Blocker] alarm che X10 → Accepted: X10 không bao giờ bị che. F2 [Major] một phát hiện mỗi host + loại → nhận một phần: không tách từng LUN (mất một HBA ra 40 dòng).
- F3–F8 [Major] mục Inbox riêng kèm CI, giữ phát hiện khi chưa xét được, `since` thay số lần, LUN không datastore, tắt sẵn, đọc ở bước cuối phiên → Accepted. Đếm theo HBA → Deferred.
# VC-5, Gate 2 vòng 1 (26/12): PASS WITH CONCERNS
- F1 [Major] LUN một đường / RAID trong máy phá nhịp 6 giờ → Accepted. F2 [Major] `since` không theo mức độ → Accepted: thêm `low`. F3 [Major] thiếu quy tắc 1 và bản đồ code → Accepted.
- F4 host mất kết nối, F5 host lỗi kéo cả lô, F7 lọc host, F8 lời văn → Accepted. F6 ngân sách chỉ kiểm giữa hai lời gọi → giữ, ghi trong mã.
# VC-5, Gate 2 vòng 2 (26/12): PASS WITH CONCERNS, chỉ Minor
- F1 `known` lỗi làm dừng đồng bộ → Accepted: đọc lại hết. F3 đường chết không có transport → Accepted. F4 X09 đếm host mất kết nối → Accepted. F2 LUN đã gỡ mà chưa detach làm host đọc mỗi giờ → chấp nhận, ghi ở HISTORY.
