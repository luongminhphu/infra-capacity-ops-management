# CHALLENGES — UX
# Gate 1 (23/12): PASS WITH CONCERNS, 0 Blocker
- F1 [Major] đổi câu lý do = đổi khoá sự cố của disk pool (khoá chứa nguyên tiêu đề; hiện mỗi ngày đổi "N ngày" đã mở sự cố mới): Accepted → `alert_key` ổn định `bkf|Storage|<pool>`; lúc phát hành mỗi pool đang xấu đóng / mở lại một lần
- F2 [Major] D1 / D2 lệch MASTER: Accepted → sửa MASTER, `pages/trang-chu.md`, `pages/dieu-hanh.md` cùng PR
- F3 [Major] hai luật "cùng lỗi": Accepted → danh sách sự cố trả `sig` từ `assist.signature`, JS không tự tính
- F4 [Major] gom dòng: Accepted → khoá thêm người được giao; dòng chập chờn không bị gom; nhớ nhóm đã mở; nút chỉ dựng lại danh sách và đưa focus vào dòng vừa hiện
- F5 [Minor] nhãn ⓘ: Accepted (ô không ẩn, sinh id, lấy chữ trước khi chèn, không đè tên có sẵn, bỏ qua nhãn nhiều ô)
- F6 [Minor] Accepted: con trỏ tay cho `th[data-key]`; thử CSS trên trình duyệt trước
- F7 [Minor] Accepted: "ngưỡng high-water", `<= 0` mới là "đã chạm", sửa test, câu Flex không lặp
- F8 [Minor] Accepted: đếm riêng cluster / hệ thống, cắt "và N mảng khác", câu riêng khi chưa có capacity
- F9 [Minor] Accepted: `uiMoreMenu` trả focus sau hộp thoại; *Ghi cách xử lý* vẫn là nút (giữ TL-2), chỉ *Số phiếu* và *Giao việc* vào menu
- F10 [Minor] Accepted: thao tác có `page` + `admin`; thiếu quyền quét thì còn dòng trạng thái phía trên; ui_audit chờ hết khung tải, có trần
# Gate 2 (23/12): PASS WITH CONCERNS, 0 Blocker
- F1 [Major] khoá pool thiếu NetBackup: Accepted → finding mang `key` = `<nbuKey>|<pool>`, test hai server trùng tên
- F2 [Major] pill ô U không theo 4 mức: Accepted → pill giữ nhãn mức, "N lỗi vị trí" ở dòng phụ
- F3–F6, F8 [Minor] Accepted: chỉ ẩn tiền khi thật sự bằng 0; câu Capacity ghi "toàn tổ chức"; câu chữ MASTER; *Xem thêm* chọn luôn dòng vừa hiện; Tổng quan DC khi chưa có dữ liệu
- F7 [Minor] nhóm gập lại khi rời dòng chọn: Rejected (đúng ý: chỉ nhóm người dùng tự mở mới giữ mở); regex mỗi tên: Accepted
- F9 [Minor] Accepted chữ cũ còn sót; Flex bỏ ngày lịch: Rejected (bảng pool cùng trang có ngày). F10 [Minor] Rejected: không có chỗ nào ghi đè dòng trợ giúp của ô tiền
- /simplify chưa sửa: `alert_key` ổn định cho mọi nhóm backup khác; CSS "chip một hàng cuộn" lặp 3 nơi; tên đối tượng của sự cố không gắn CI suy từ tiêu đề; câu vòng đời thiết bị viết ở 2 trang
