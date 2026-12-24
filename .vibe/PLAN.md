# Mục tiêu
UI9: điểm /impeccable critique trung bình 9 phần của app từ 26,6 lên ≥ 35/40 (chủ sản phẩm, 24/12/2026). Điểm nền và lỗi từng phần: `/mnt/project-files/critique/2026-12-24/nen-P1…P9.md` (không commit). Merge: chủ sản phẩm uỷ quyền "Tự merge PR vào main sau mỗi thay đổi mà không cần tôi duyệt" cho mọi PR của đợt này, sau khi đủ kiểm chứng.
# Ngoài phạm vi
Không cột / bảng DB mới; không đổi công thức capacity, sizing, điểm sức khoẻ, tiền; không client nguồn dữ liệu; không đổi token màu, font, cấu trúc menu (đường dẫn cũ giữ nguyên). Không sửa để "lấy điểm": chỉ sửa điều người dùng gặp thật.
# Ràng buộc & quyết định
- D1 Cách chấm chốt trước: mỗi phần hai người chấm mới, độc lập, cùng đề bài (`/tmp/ui/brief-A.md`), không biết mục tiêu / điểm cũ / thay đổi; điểm phần = trung bình hai người, điểm app = trung bình 9 phần. Tối đa 3 lượt chấm lại, báo điểm thật kể cả khi chưa đạt.
- D2 Sửa ở tầng chung trước (UI9-0), các phần chỉ áp dụng: lỗi nhập nằm ở ô (`uiFormValid`, `uiFieldError`), không `uiAlert` cho lỗi nhập, form / hộp thoại giữ nguyên chữ đã gõ; mọi lệnh ghi xong có `uiToast` nêu tên đối tượng, kèm Hoàn tác khi đảo được bằng API sẵn có; bảng ở điện thoại dùng `.table-stack`; nút xuất / phụ gom `uiMoreMenu`; trang mở bằng `uiVerdict` nêu điều nặng nhất và tên đối tượng, không lặp ở KPI.
- D3 Chưa đọc được dữ liệu thì không bao giờ hiện mức AN TOÀN.
- D4 Focus: phần tử đang focus bị vẽ lại thì focus về phần tử tương ứng, không rơi về `<body>` (một chỗ trong `ui.js`).
- D5 Ô tiền: giữ `type=number`, dán "1.200.000.000 đ" / "1.200.000,00" thành số nguyên, phím ngăn cách hàng nghìn bị bỏ qua.
- D6 Bảo hành Dell hết hạn là pill riêng cạnh pill "Phần cứng", không đổi mức phần cứng (mức này đi vào sự kiện và điểm).
- D7 Độ phủ Sophos: hai phép đo khác nhau giữ nguyên, hai trang đặt tên rõ "Có agent" / "Đạt" và nói vì sao khác; PDF, Excel, ISO, Inbox không đổi (C-03).
- D8 Sửa đợt bảo trì, sửa phiếu đã duyệt: chỉ làm nếu API sẵn có hoặc thêm được route nhỏ có `require_admin`, audit và test; hoàn tác xoá = tạo lại bằng API tạo.
- D9 Ngưỡng backup và quy tắc đối soát: kiểm khoảng ở server (400 có `field`), giao diện chặn trước.
# Tiêu chí hoàn thành
- [ ] Mỗi PR: pytest, pyflakes, `node --check`, `ui_audit.js` 1440 + 390 không cuộn ngang và không lỗi JS, Gate 2, /simplify, /security-review.
- [ ] Mọi lỗi P1 trong 9 báo cáo nền được thử lại trên bản demo và không còn.
- [ ] Trung bình 9 phần ≥ 35/40 theo D1, hoặc báo điểm thật sau lượt chấm cuối.
# Task (mỗi dòng một PR, thứ tự merge từ trên xuống)
| ID | Phần (điểm nền) | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| UI9-0 | Nền chung: sheet điện thoại, ô tiền, lỗi nhập native, focus, `/None` ở nguồn Elastic | — | TB | doing |
| UI9-5 | Quy hoạch (23) | 0 | Cao (số liệu nhập) | todo |
| UI9-4 | Sự cố & thay đổi (25) | 0 | Cao (route, SLA) | todo |
| UI9-9 | Báo cáo & Cài đặt (25) | 0 | Cao (cài đặt chung) | todo |
| UI9-7 | Owner & Bảo mật (26) | 0 | TB | todo |
| UI9-3 | Backup & DR (27) | 0 | TB | todo |
| UI9-8 | Tài chính (27) | 0 | Cao (tiền) | todo |
| UI9-2 | Capacity & Sức khoẻ (28) | 0 | TB | todo |
| UI9-6 | Kiểm kê & DC (28) | 0 | TB | todo |
| UI9-1 | Trang chủ & khung (30) | 0 | TB | todo |
| UI9-R | Chấm lại, sửa vòng 2 các phần thấp nhất | tất cả | — | todo |
# Hoãn
(chưa có)
