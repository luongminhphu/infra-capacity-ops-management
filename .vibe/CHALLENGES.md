# VC-3, Gate 1 (26/12): BLOCK ở phần IOPS limit → nhận hết
- F1 [Blocker] cộng dồn limit theo datastore là sai → Accepted: so với limit nhỏ nhất, nhiều đĩa thì nói chưa biết đĩa nào.
- F2 [Blocker] chưa rõ độ trễ có gồm thời gian chờ do limit → Accepted: không bao giờ là "mạnh".
- F3 [Major] VM không chậm thì thiếu số IOPS → Accepted: đọc cả VM có limit. F4 [Major] so chuỗi loại policy → Accepted: chuẩn hoá.
- F5 [Major] client backup mang tên khác → Accepted: đổi chữ, bỏ mức. F6 [Major] VM trùng tên → Accepted: chưa đọc được. F7 [Minor] → Accepted.
# VC-3, Gate 2 (26/12): PASS WITH CONCERNS
- F1 [Major] nêu limit cả khi đã đo và còn xa limit → Accepted: im lặng; câu "trước khi tìm lỗi ở storage" chỉ khi chạm limit.
- F2 pod cũ trả lời thiếu `disks` → Accepted. F3 thiếu test lọc owner → Accepted; tên policy qua khoá dùng chung giữ lại: bộ lọc owner là phạm vi xem của người có quyền Backup, bỏ đi thì mất căn cứ kết luận.
- F4 số đếm *chưa đọc được đĩa* và bảng đĩa khi chưa có đường đi storage → Accepted. F5 tốc độ → đã đo: 84 ms với 4.000 VM đều có đĩa independent (SQLite), giữ nguyên.
- Q1, Q2 (loại policy, cách đặt tên client của job VMware ở HSC) → kiểm sau deploy, ghi trong PR.
