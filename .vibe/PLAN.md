# Mục tiêu
UI12: thêm một đợt nâng điểm giao diện (chủ sản phẩm chọn trên thẻ 25/12/2026 16:44), mục tiêu critique trung bình 35/40 (đang 30,6). Hai đợt trước chỉ sửa danh sách lỗi từng trang và điểm đứng yên; đợt này sửa thứ làm mỗi tiêu chí mắc ở 3 trên mọi phần: cách đếm, thuật ngữ, thanh lọc, nút chính, dòng quá cao ở điện thoại, thao tác hàng loạt; cộng các việc từng hoãn vì cần API.
Một PR, tự merge (uỷ quyền 24/12 23:15 cho chuỗi này), sau đó chấm lại ĐÚNG MỘT lần.
Nguồn: `/mnt/project-files/critique/2026-12-25-ui11/P1a…P9b.md`.
# Ngoài phạm vi
Đổi công thức / ngưỡng / cách tính mức; việc chờ chủ sản phẩm (HA host lỗi chặn kiểm tra trước, overcommit trong SLA, đích KPI, RTO bắt buộc, trả phiếu đã duyệt, mức alarm datastore ở Inbox); xoá hẳn tài khoản.
# Ràng buộc & quyết định
- D1 Một cách đếm: "N việc" chỉ cho mục Inbox; đối tượng gọi đúng tên; hai số cạnh nhau nối bằng "N đối tượng gộp trong M việc".
- D2 Điện thoại: `table-stack[data-fold=N]` (`uiRowFold`, ui.js) gập phần phụ của dòng; khối gập mặc định "Bộ lọc và thao tác", khối thứ hai của trang có tên riêng.
- D3 Lỗi kết nối: `shared/neterr.explain` cho câu nguyên nhân + bước tiếp theo, chữ gốc ở `detail` / `errorDetail`.
- D4 Khoá tài khoản cục bộ: `users.disabled_at` (additive), chặn ở `security.local_login_allowed` nên phiên, mật khẩu, passkey, token MCP, quyền admin cùng tắt; khoá thì tăng `session_version`, huỷ link mời, thu hồi token MCP; không tự khoá mình, không khoá tài khoản dự phòng. Huỷ link mời `DELETE /users/{id}/passkey-invite`.
- D5 Kênh nhận cảnh báo hiện ở tab Cảnh báo (cùng khối, cùng API và quyền; module tắt / thiếu quyền thì nói lý do), trang Chi phí liên kết sang.
- D6 Tab "Ổ đĩa trong HĐH" ở Sức khoẻ hạ tầng; việc Capacity giữ ở Tổng quan, trang Phát hiện nói rõ quan hệ hai số.
- D7 Sizing khác chính sách: nói ra + thêm "% so với chính sách", không đổi công thức. Di chuyển VM: hiện hai cluster.
- D8 Giữ các QĐ của UI9–UI11 trong HISTORY.md.
# Tiêu chí hoàn thành (kiểm chứng được)
- [ ] pytest toàn bộ pass (trừ ca phụ thuộc thứ tự có sẵn); pyflakes, node --check sạch
- [ ] 1440 + 390 px mọi trang: không lỗi JS, không cuộn ngang
- [ ] Mỗi mục trong báo cáo từng phần: đã sửa / không làm + lý do
- [ ] 18 lượt chấm lại, báo cáo trung thực
# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| T-00 | Nền chung: khoá tài khoản, huỷ link mời, `neterr`, `uiRowFold` (Opus) | — | Cao (auth, schema) | done |
| T-01…T-09 | Phần P1…P9 theo hai báo cáo của phần, `sonnet-coder`, file tách nhau | T-00 | TB | doing |
| T-10 | Verify, Gate 2, /simplify, /security-review, PR, merge | T-01…T-09 | Cao | todo |
| T-11 | Chấm lại 18 lượt mù, sửa lỗi thật, tổng kết | T-10 | — | todo |
# Hoãn
Xem mục *Mở* của từng tính năng trong `HISTORY.md`.
