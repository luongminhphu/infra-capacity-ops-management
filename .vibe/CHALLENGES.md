# VC-5, Gate 1 (26/12): BLOCK → sửa kế hoạch
- F1 [Blocker] alarm che X10 → Accepted: X10 không bao giờ bị che. F2 [Major] một phát hiện mỗi host + loại → nhận một phần: không tách từng LUN (mất một HBA ra 40 dòng).
- F3–F8 [Major] mục Inbox riêng kèm CI, giữ phát hiện khi chưa xét được, `since` thay số lần, LUN không datastore, tắt sẵn, đọc ở bước cuối phiên → Accepted. Đếm theo HBA → Deferred.
# VC-5, Gate 2 vòng 1 (26/12): PASS WITH CONCERNS
- F1 [Major] LUN một đường / RAID trong máy phá nhịp 6 giờ → Accepted. F2 [Major] `since` không theo mức độ → Accepted: thêm `low`. F3 [Major] thiếu quy tắc 1 và bản đồ code → Accepted.
- F4 host mất kết nối, F5 host lỗi kéo cả lô, F7 lọc host, F8 lời văn → Accepted. F6 ngân sách chỉ kiểm giữa hai lời gọi → giữ, ghi trong mã.
# VC-5, Gate 2 vòng 2 (26/12): PASS WITH CONCERNS, chỉ Minor
- F1 `known` lỗi làm dừng đồng bộ → Accepted: đọc lại hết. F3 đường chết không có transport → Accepted. F4 X09 đếm host mất kết nối → Accepted. F2 LUN đã gỡ mà chưa detach làm host đọc mỗi giờ → chấp nhận, ghi ở HISTORY.
# TV-2a, Gate 1 (26/12): BLOCK → nhận hết (bản đủ: project files `vcenter-depth/tv2a-ke-hoach.md`)
- [Blocker] chỉ xét cấp phát, không xét tải thật → Accepted: thêm hai phép theo đỉnh 30 ngày. [Blocker] chưa đo được coi là đạt → Accepted: nêu lý do, không ra số.
# TV-2a, Gate 2 (26/12): PASS WITH CONCERNS
- F1 [Major] luật cấm chạy trên nhóm host: bỏ nhiều host cùng lúc hết chỗ cho VM → Accepted: giữ ≥ 2 host ngoài nhóm.
- F2 [Major] đỉnh 30 ngày có 16 ngày chỉ còn 4 mẫu → Accepted: cần 10 ngày có ≥ 8 lần đọc, ghi rõ trong hướng dẫn.
- F3 [Major] VM tắt dịp nghỉ làm mọi phép tính lỏng → Accepted: giữ chỗ theo mức cấp phát cao nhất 30 ngày.
- F4 [Minor] lỗi khối mới làm hỏng cả trang; không cache → Rejected phần chặn lỗi (giấu lỗi tệ hơn), Accepted phần chỉ đọc vCenter có đề xuất; thời gian truy vấn ghi ở Mở.
- F5 [Minor] tiêu đề cộng cả host thừa sẵn → Accepted. Q1 host kế tiếp bị chặn vì gì → chưa làm.
# TV-1, Gate 1 (26/12)
- Uplink: BLOCK, không có số đo từng card → bỏ, ghi ở Hoãn. Gắn vào Trợ lý sự cố: BLOCK → thu hẹp: chỉ sự cố mở, cùng loại nguyên nhân, VM của sự cố nằm trong nhóm.
# TV-2b, Gate 1 (26/12): PASS WITH CONCERNS → nhận hết (bản đủ: project files `vcenter-depth/tv2b-ke-hoach.md`)
- F1 [Major] "đã kiểm" phải xét theo từng hệ thống; F2 giới hạn 255 ký tự; F3 X08 chỉ tính 2 VM của chính hệ thống chung host; F4 chỉ lấy "HA tắt", tách dừng cả / một phần; F5 X01 lộ hệ thống khác sang cổng Owner → Accepted.
# TV-2b, Gate 2 (26/12): vòng 1 PASS WITH CONCERNS, vòng 2 PASS
- F1 [Major] tên hệ thống khác vẫn sang cổng Owner qua `facets.top` và tên sự cố (có từ trước) → Accepted: `profile.shown`. F2 [Major] luật vừa bật bị coi là đã kiểm → Accepted: lưu cả luật tắt.
- F3 host ngoài dịch vụ, F4 bỏ qua hết hạn, F5 lý do chấp nhận sang owner, F6 link, Q1 tách "Không áp dụng" → Accepted.
