# VC-1, Gate 1 (26/12): hai Blocker, mọi góp ý đã nhận (bản đủ: project files `vcenter-depth/phan-bien.md`)
- [Blocker] chữ trong guestinfo giả được dòng "numCPU: 1 -> 9" → Accepted: spec và chữ phải khớp (D2).
- [Blocker] spec gửi lại giá trị cũ thành thay đổi giả → Accepted cùng D2.
- [Major] dòng cũ đã lưu bí mật → hết hiệu lực: chưa dòng thật nào được lưu (D4).
# Gate 2 (26/12): PASS WITH CONCERNS
- F1 [Major] event alarm và DRS lần đầu đổ vào bảng → Accepted: bỏ alarm, chặn 50.000 dòng ở file A.8.32. DRS giữ, có bộ lọc loại.
- F2 [Major] sự cố HA / host, X06, *đã dọn* bắt đầu chạy với event thật → Accepted: host mất kết nối khi bảo trì không mở sự cố, ghi vào tài liệu và PR.
- F3 [Minor] giả được giá trị "trước" qua ghi chú nhiều dòng → Rejected: chỉ người đang đổi cấu hình VM làm được; cắt ở dấu nháy đầu sẽ mất phần lớn thay đổi thật.
- F4 [Minor] scrub thừa → Accepted, xoá. F5 event lạ làm kẹt con trỏ, đĩa đổi dung lượng không đọc được → Accepted.
- Chưa trả lời được trong cloud: số event mỗi ngày và định dạng chữ thật của `configChanges` ở HSC.
