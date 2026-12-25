# CHALLENGES (UI12) — Gate 1: PASS WITH CONCERNS, 0 Blocker / 4 Major / 4 Minor
- C-01 [Major] Việc Capacity / N+1 chuyển sang tab Phát hiện sẽ trỏ tới trang không hiện nó: Accepted → giữ ở Tổng quan, chỉ chuyển việc ổ đĩa HĐH.
- C-02 [Major] Khối kênh nhận hỏng khi module Chi phí tắt / thiếu quyền: Accepted → nói lý do + bước tiếp, không đổi quyền.
- C-03 [Major] 9 coder ghi đè file chung: Accepted → mỗi phần một worktree + nhánh, ghép bằng git, khối CSS có sẵn.
- C-04 [Major] `uiRowFold` lệch ngưỡng 599 / 639 px, có thể giấu mức xấu: Accepted → cùng 599 px, tự giữ ô có mức xấu / nút / ô nhập.
- C-05 [Minor] Mở khoá làm token MCP sống lại: Accepted → thu hồi khi khoá, thêm test mật khẩu + token.
- C-06 [Minor] `neterr` khớp quá rộng: Accepted → bỏ qua khi máy chủ đã trả mã HTTP; `lastTest` có `detail`.
- C-07 [Minor] Khoá không đòi xác nhận lại danh tính: Rejected, khoá là thao tác phòng vệ, giống thu hồi passkey; pod cũ lúc rollout chưa biết `disabled_at` vài phút: ghi vào PR.
- C-08 [Minor] Một lần chấm lại có phân biệt được với nhiễu không: chấp nhận, báo cáo kèm độ lệch giữa hai lượt.
## Gate 2 (hai nửa, PASS WITH CONCERNS, 0 Blocker / 4 Major)
- C-09 [Major] Ô tiền kẹt lỗi sau khi gõ nhầm chữ: Accepted → chỉ nhắc, không khoá ô.
- C-10 [Major] Handler của hộp "Gán owner" rò sang hộp khác: Accepted → `uiPanelDialog` xoá mọi handler cũ.
- C-11 [Major] Kiểm tra nhiều mục tiêu kết luận "Có thể làm" khi chưa tính cùng vắng: Accepted → cao nhất là "Cần xem lại".
- C-12 [Major] `/infra/snapshots` gọi `find_vms` hai lần: Accepted → `attach_system` trả luôn `ciId`; độ phủ backup dùng chung.
- C-13 [Minor] `client_extras` chỉ chạy ở trang Backup; "Nhận việc" so thêm vCenter; khối gập trùng tên; hoàn tác khi bấm "Dừng": Accepted.
- C-14 [Minor] Tên người thêm từ khoá loại trừ hiện cho mọi người xem Backup: Rejected, cùng kiểu tên người nhận việc.
- C-15 [Minor] Dòng gia hạn: hợp đồng kỳ trước đã ký thì vẫn phủ kỳ mới, chưa ký thì tạo hợp đồng riêng: giữ.
- C-16 [Minor] Khoá dòng ổ đĩa thiếu vCenter: Rejected, trang đã ghép vCenter vào khoá.
