# TV-1, Gate 1 (26/12)
- Uplink: BLOCK, không có số đo từng card → bỏ, ghi ở Hoãn. Gắn vào Trợ lý sự cố: BLOCK → thu hẹp: chỉ sự cố mở, cùng loại nguyên nhân, VM của sự cố nằm trong nhóm.
# TV-1, Gate 2 (26/12): PASS WITH CONCERNS
- F1 [Major] host chưa đọc được đường mà cũng chậm ở datastore đó bị bỏ qua → Accepted: chỉ host đang mất đường mới không phản bác. F2 [Major] Trợ lý chỉ xét một cluster nên có thể khác trang → Accepted: xét thêm mọi VM chờ disk của vCenter, có test.
- F3 còn 3/4 đường vẫn nêu → Accepted: chỉ khi mất từ nửa số đường, ghi giờ đọc. F4 sự cố host không vì disk → Accepted. F6, F7 (API cũ khi rollout, hai CI trùng khoá, hai pool trùng tên) → Accepted.
- F5 chi phí ở vCenter thật chưa đo → ghi ở Mở. Q1 người chỉ có quyền Sự cố thấy tên pool / host → giữ như các nguyên nhân sẵn có.
