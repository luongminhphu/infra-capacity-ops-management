# CHALLENGES: UI10
## Gate 1 (PASS WITH CONCERNS, 2 Blocker / 3 Major / 1 Minor)
- C-01 [Blocker] `level=na` cho tủ làm vỡ Excel / web, che cảnh báo U: Accepted, giữ `level`, nhãn theo `powerStatus`.
- C-02 [Blocker] Đổi kết quả `assess` làm đổi `result_hash` của bản chụp: Accepted, chỉ sửa lớp hiển thị.
- C-03 [Major] `spend/report.py` dùng trạng thái thô: Accepted, một hàm nhãn chung; bộ lọc giữ nguyên.
- C-04 [Major] File hai brief cùng sửa: Accepted, chia theo chủ file; `modules.css` có 9 khối đặt sẵn.
- C-05 [Major] Việc đổi nghiệp vụ (kênh gửi, diễn tập, hoàn tác duyệt): Accepted, đưa ra ngoài phạm vi.
- C-06 [Minor] Gom dòng Inbox làm đổi `alertKey`: Accepted, gom ở `home.js`.
