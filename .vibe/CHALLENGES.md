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
