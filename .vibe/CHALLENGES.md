# Challenges — KB
Gate 1 (2 Blocker, 10 Major): đã xử lý, kết quả nằm trong D1–D6 của PLAN.md.
Gate 2 KB-1 (0 Blocker, 2 Major, 3 Minor), đã sửa cả 5: worker PDF không nạp database; phiên bản Sizing để trống thì lấy sổ ("1.0" cũ không kèm mã cũng coi là trống); lớp CSS riêng cho biên bản kiểm kê; hoàn tác về mặc định thì xoá dòng, tên lấy từ `DEFAULTS`; đọc DB ngoài khoá.
Giữ nguyên có chủ ý: Capacity Điều hành / Kỹ thuật / Quy hoạch chung một mã, hồ sơ dự án chung một mã, theo danh mục anh Phú đã duyệt.
/simplify KB-1 chưa làm: `logo_data_url` vẫn truyền qua 5 nhóm báo cáo dù `frame()` đã có logo; "Người lập" còn viết ở từng báo cáo (xem lại ở KB-4 cùng ô ký).

Gate 2 KB-2 (0 Blocker, 1 Major, 4 Minor): sửa ngày năm 9999 / trước 1900 (giữ chữ), ngày không nhận định dạng số của cột, `_narrow_title` chạy lại được. Giữ nguyên: file BOM không có mã (file dữ liệu); xuất 100.000 dòng mất ~25 giây.
Rà bảo mật KB-2: giới hạn 300 cột / 50 sheet ở `/api/export/xlsx`, độ rộng cột tính một lần; logo qua `shared/logo.py` (tối đa 8 triệu điểm ảnh, kiểm trước khi giải nén); ô tổng quan Sizing không thành công thức.
/simplify KB-2 chưa làm (đổi hình thức file Audit đã được duyệt): `_grid` của `excel_dc_list` / `excel_dc_catalog` vẽ lại bảng của `_write_rows`; `_wrap_long` và `_fit_heights` là hai cách ước lượng chiều cao dòng.

Gate 2 KB-3: đã sửa F1–F6 (email cảnh báo không thêm chi tiết mới so với phần chữ). Giữ nguyên: `shared/mail_frame` đọc `documents.service.frame`; bản nháp cá nhân cũng có logo và phân loại; email cảnh báo chỉ in IP khi mục có sẵn IP.
