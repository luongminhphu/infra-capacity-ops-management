# CHALLENGES — CQ (critique vòng 3)
# Gate 1 (23/12): PASS WITH CONCERNS, 0 Blocker
- F1 [Major] route `bulk/ack` khai trước `/{iid}/{action}`: Accepted (đã có trong brief)
- F2 [Major] Hoàn tác gỡ nhầm dấu nhận của người khác: Accepted → bulk trả id thật sự đã nhận, Hoàn tác chỉ các id đó; `unack` chỉ chính người nhận hoặc admin (403)
- F3 [Major] ngày giờ gõ sai thành rỗng: Accepted → mọi nơi đọc gọi `uiFormValid` / `uiDatesValid` trước; gõ sai thì không gọi API
- F4 [Major] 7 ô, không phải 5; `uiDateUpgrade` cứng theo ngày: Accepted → tham số hoá trong ui.js, giữ dấu `data-date-on`
- F5 [Major] phím: Accepted → chỉ nhận từ body / html / `#pageTitle` và `isTrusted`; `G` nuốt phím thứ hai, hạn 1,5 giây, không chạy khi có dialog
- F6 [Major] hai pill Backup: Accepted → câu kết luận gồm mọi pill đang hiện (độ phủ, đánh giá RPO, agent, Zabbix, Sophos, phát hiện), bỏ mức `na`; VM tắt mà khối vẫn hiện pill thì vẫn tính (không để câu nhẹ hơn pill)
- F7 [Major] bỏ `*` gõ tay: Accepted → giữ `*` gõ tay ở ô không có `required`; CSS không sinh thêm khi nhãn đã có dấu (class `req-manual`)
- F8 [Minor] Accepted: `reopen` đặt lại `peak_level` theo sự kiện đang mở
- F9 [Minor] Accepted một phần: bulk là một UPDATE có điều kiện `status='open'`; `unack` / `reopen` đọc rồi ghi như `ack` (tự lành sau một vòng)
- F10 [Minor] Accepted: `recentEntity`, `pinnedPages` qua `_clean_prefs`, cắt độ dài
- F11 [Minor] Accepted: 409 của Hoàn tác hiện đúng câu lý do; Hoàn tác không trả lại ghi chú (ghi vào hướng dẫn)
- F12 [Minor] Accepted: nhận 12 chữ số liền
- Q1 `reopen` trong 7 ngày kể từ lúc đóng (sau đó 409), để số kỳ cũ không đổi. Q2 `unack` giữ người được giao. Q3 toast ghi rõ sự cố vẫn mở

# Gate 2 lần 1 (23/12): PASS WITH CONCERNS, 0 Blocker
- F1–F4, F7, F5 (Capacity) sửa; F6 trả lại như cũ; F8 ghi vào tài liệu; vòng 2: F1, F3–F8 sửa, F2 (đúng 100 % ở PDF / Excel) Deferred → HISTORY CQ (1)
# Gate 2 lần 2 (23/12): PASS WITH CONCERNS, 0 Blocker
- F1 [Major] "Kiểm tra kết nối" xoá dấu chưa lưu của khung AI: Accepted → `saved: false`
- F2, F3, F5, F6 [Minor] Accepted, đã sửa (chạy ngay thì hỏi trước, thêm / xoá site tính là sửa, chỉ lỗi 500 thêm câu "thử lại", số đếm đầu tiêu đề). Giới hạn 3 kịch bản ở web là chủ ý
- F4 [Minor] giờ gõ theo đồng hồ máy: Deferred → HISTORY CQ (2)
