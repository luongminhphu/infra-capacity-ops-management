# VC-2, Gate 1 (26/12): FAIL → nhận hết, sửa trong kế hoạch
- F1 [Blocker] PermissionError là OSError nên mất cả kiểm kê → Accepted (D4).
- F2 [Blocker] thiếu 9 thuộc tính đọc thẳng; đọc alarm bị chặn thì xoá sạch alarm → Accepted (D1, D6).
- F3 [Major] so tên kiểu là giòn → Accepted: `isinstance`.
- F4 [Major] ma trận "Đọc được" sai chỗ → Accepted: chỉ ghi phần None và lệnh bị chặn, lưu cả khi phần phân quyền lỗi. vCenter chưa từng đọc được phân quyền thì chỉ có trong log.
- F5 [Major] nhánh dự phòng vô ích → Accepted, xoá (D5). F6 [Major] test không chứng minh → Accepted: máy chủ giả dưới stub thật.
- Q2 phần đếm chuyển sang VC-3 (đĩa) và VC-4 (pool, tag). Q3 không có công tắc theo nguồn: lùi bằng image cũ.
