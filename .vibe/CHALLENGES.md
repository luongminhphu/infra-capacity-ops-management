# CHALLENGES (UI13)
Gate 1: PASS WITH CONCERNS, 0 Blocker / 5 Major / 3 Minor
- C-01 [Major] Trang chủ đánh dấu xong rồi mới đóng sự cố, bị từ chối giữa chừng: Accepted → đóng trước, xong mới đánh dấu; nút "Đóng cả" đòi ghi chú khi VƯỢT NGƯỠNG hoặc gộp nhiều.
- C-02 [Major] Đóng nhiều bị từ chối một phần: Accepted → hỏi bắt buộc khi có dòng crit + còn lỗi + chưa ghi chú; mức = mức cao nhất của sự cố, "còn lỗi" = `_active_faults`.
- C-03 [Major] Khoá trùng của thiết bị là `asset_key`: Accepted → IntegrityError → 409, có test nhập lại rồi hoàn tác.
- C-04 [Major] FK tuỳ chọn đã mất không nên 409: Accepted → về NULL, FK bắt buộc mới 409, kiểm cả trên SQLite; giữ một tầng cha – con. Chỗ U đã bị chiếm: khôi phục và để trang tủ báo chồng chỗ như mọi lỗi vị trí.
- C-05 [Major] Kiểu dữ liệu khi chụp: Accepted (đã làm theo mọi cột của bảng, dùng chung bộ mã hoá của sao lưu cấu hình).
- C-06 [Minor] Dọn bản chụp + audit khôi phục: Accepted → job retention.
- C-07 [Minor] Hạn 24 giờ trong chính câu DELETE: Accepted.
- C-08 [Minor] Ghi chú trống giữ ghi chú cũ: chấp nhận. Sự kiện một lần (HA restart) đóng không cần lý do vì không còn lỗi đang mở.
## Gate 2 (PASS WITH CONCERNS, 0 Blocker / 0 Major / 6 Minor); rà bảo mật: không có lỗi khai thác được
- F2 VM ngừng backup > 30 ngày bị báo "lệch": Accepted → không có job thành công thì để RPO lo, không báo lệch.
- F5 Tủ đã xoá mà còn vị trí U khi hoàn tác: Accepted → về chưa đặt + test.
- F1 Nút Hoàn tác chỉ hiện theo toast, server giữ 24 giờ: chấp nhận, ghi rõ trong tài liệu.
- F3 API chưa bắt lý do từ chối: Deferred tới bản sau (trang cũ còn mở lúc rollout). F4 hai pod: ghi ở PR. F6 tên hàm riêng của `config_backup`: bỏ qua.
