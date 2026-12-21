# LOG
- 21/12 RK bắt đầu từ /impeccable critique (29/40; P2 trang tủ). Bỏ Gate 1: đổi giao diện một trang, không chạm vùng nhạy cảm, không schema / số liệu; vẫn chạy Gate 2.
- 21/12 RK-1 code + Gate 2 PASS WITH CONCERNS (F1–F4, F6 sửa; F5 một phần, focus hoãn). DEMO: bản vẽ 870→686 px (1440), 1462→944 px (390); ui_audit toàn app 0 lỗi.
- 21/12 /simplify (4 lượt): sửa gom lại nhóm KPI toàn tổ chức (`rkCut` một lần). Bỏ qua: nút *Thêm khu vực* viết 2 dạng (khi chưa có khu vực cần nút hiện), số chưa đặt / OME thiếu lặp ở kết luận và ô KPI (quyết định sản phẩm), lý do mức tủ dựng lại ở frontend thay vì backend gửi (rủi ro trôi nhỏ).
- 21/12 /security-review: không có phát hiện ≥ 8 (câu kết luận / ý phụ qua esc của uiVerdict, nhãn menu qua esc, mục menu là hằng).
- 21/12 pytest toàn bộ 3340 passed / 7 skipped; gộp HISTORY "RK"; PR chờ chủ SP duyệt.
- 21/12 Sửa lỗi "không thêm được nhà cung cấp": trang Nhà cung cấp chưa từng có nút tạo (API `POST /spend/vendors` có sẵn). Thêm nút + dùng lại form sửa (`vdEdit(null)`); trùng tên chuẩn hoá → báo, không ghi đè hồ sơ cũ. Bỏ Gate 1 / Gate 2: sửa UI một trang, không backend / schema / tiền. DEMO 1440 + 390: tạo được, trùng tên báo đúng, 0 lỗi JS. pytest 3340 passed / 7 skipped.
