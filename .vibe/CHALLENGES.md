# VC-2, Gate 1 (26/12): FAIL → nhận hết, sửa trong kế hoạch
- F1 [Blocker] PermissionError là OSError nên mất cả kiểm kê → Accepted (D4).
- F2 [Blocker] thiếu 9 thuộc tính đọc thẳng; đọc alarm bị chặn thì xoá sạch alarm → Accepted (D1, D6).
- F3 [Major] so tên kiểu là giòn → Accepted: `isinstance`.
- F4 [Major] ma trận "Đọc được" sai chỗ → Accepted: chỉ ghi phần None và lệnh bị chặn, lưu cả khi phần phân quyền lỗi. vCenter chưa từng đọc được phân quyền thì chỉ có trong log.
- F5 [Major] nhánh dự phòng vô ích → Accepted, xoá (D5). F6 [Major] test không chứng minh → Accepted: máy chủ giả dưới stub thật.
- Q2 phần đếm chuyển sang VC-3 (đĩa) và VC-4 (pool, tag). Q3 không có công tắc theo nguồn: lùi bằng image cũ.
# VC-2, Gate 2 (26/12): PASS WITH CONCERNS, chỉ Minor
- F1 QueryOptions mở cho cài đặt vCenter → Accepted: chỉ `Syslog.global.logHost`. F2 câu "Đọc đủ" nói quá → Accepted, đổi câu. F3 chặn ở kiểm kê chính chỉ nằm trong log → Accepted (`public_error`); quét datastore vẫn chỉ có trong log.
- F5 log lặp → Accepted. F6 rò phiên khi khoá hỏng → Accepted. F4 alarm giữ lại không ghi tuổi → Deferred (PLAN, Hoãn).
- Q1 mục Inbox khi có lệnh bị chặn → Deferred: xem sau lượt chạy thật đầu tiên.
