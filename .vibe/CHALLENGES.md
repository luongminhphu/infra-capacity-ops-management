# TV-1, Gate 1 (26/12)
- Uplink: BLOCK, không có số đo từng card → bỏ, ghi ở Hoãn. Gắn vào Trợ lý sự cố: BLOCK → thu hẹp: chỉ sự cố mở, cùng loại nguyên nhân, VM của sự cố nằm trong nhóm.
# TV-2b, Gate 1 (26/12): PASS WITH CONCERNS → nhận hết (bản đủ: project files `vcenter-depth/tv2b-ke-hoach.md`)
- F1 [Major] "đã kiểm" phải xét theo từng hệ thống; F2 giới hạn 255 ký tự; F3 X08 chỉ tính 2 VM của chính hệ thống chung host; F4 chỉ lấy "HA tắt", tách dừng cả / một phần; F5 X01 lộ hệ thống khác sang cổng Owner → Accepted.
# TV-2b, Gate 2 (26/12): vòng 1 PASS WITH CONCERNS, vòng 2 PASS
- F1 [Major] tên hệ thống khác vẫn sang cổng Owner qua `facets.top` và tên sự cố (có từ trước) → Accepted: `profile.shown`. F2 [Major] luật vừa bật bị coi là đã kiểm → Accepted: lưu cả luật tắt.
- F3 host ngoài dịch vụ, F4 bỏ qua hết hạn, F5 lý do chấp nhận sang owner, F6 link, Q1 tách "Không áp dụng" → Accepted.
# TV-1, Gate 2 (26/12): PASS WITH CONCERNS
- F1 [Major] host chưa đọc được đường mà cũng chậm ở datastore đó bị bỏ qua → Accepted: chỉ host đang mất đường mới không phản bác. F2 [Major] Trợ lý chỉ xét một cluster nên có thể khác trang → Accepted: xét thêm mọi VM chờ disk của vCenter, có test.
- F3 còn 3/4 đường vẫn nêu → Accepted: chỉ khi mất từ nửa số đường, ghi giờ đọc. F4 sự cố host không vì disk → Accepted. F6, F7 (API cũ khi rollout, hai CI trùng khoá, hai pool trùng tên) → Accepted.
- F5 chi phí ở vCenter thật chưa đo → ghi ở Mở. Q1 người chỉ có quyền Sự cố thấy tên pool / host → giữ như các nguyên nhân sẵn có.
