# Mục tiêu
NH: mọi ngày hết hạn ICO đã lưu (Opex, quyền sử dụng license, bảo hành Dell từ OME, key vSphere) được nhắc qua kênh Discord / Teams / email sẵn có, một tin gộp mỗi kênh; khoản không cần gia hạn thì bỏ qua nhắc vĩnh viễn. Chủ sản phẩm yêu cầu 25/12/2026 19:07 và 19:11. Merge CHỜ DUYỆT.
# Ngoài phạm vi
Nơi nhập mới; API mới tới hãng (Pure1, WatchGuard Cloud, Microsoft Graph); mốc nhắc riêng từng khoản / từng loại; đổi giao diện trang Điều hành, Capacity (PR #439).
# Ràng buộc & quyết định
- D1 Dùng lại vòng `reminders.run`, mốc / giờ / kênh sẵn có; module Chi phí tắt thì không nhắc.
- D2 `spend/renewals.py::due` là nơi đọc duy nhất cho nhắc hạn và Lịch hạn; chỉ đọc DB, chỉ nguồn còn cấu hình, key vSphere đang dùng, entitlement `owned`.
- D3 Máy Dell có Opex bảo hành (chưa ngừng) kết thúc cùng ngày hoặc sau thì không nhắc theo Dell.
- D4 `renewal_reminder_log` (UNIQUE nguồn + ref + ngày hết hạn + mốc + kênh) cho ba nguồn mới và tin quá hạn; mốc Opex giữ ở `spend_reminder_log`.
- D5 Quá hạn: một tin, mốc 0, chỉ khi quá ≤ 30 ngày; không áp dụng cho Dell (ca WCRT ở nguồn `asset` đã báo).
- D6 Bảo hành Dell cùng ngày gộp một dòng khi gửi; log theo từng service tag.
- D7 Không gửi key vSphere, chỉ 5 ký tự cuối.
- D8 Kênh email chỉ gửi người phụ trách mà dòng không có email phụ trách: báo lỗi, không ghi đã gửi. Teams / Slack / Telegram chia tin dài như Discord.
- D9 Bỏ qua nhắc: bảng `renewal_mute` (nguồn + ref, không theo ngày), quyền Opex = Biên tập Chi phí, license / vSphere = Thao tác License, Dell = Thao tác Data Center; thiết bị *Không mua bảo hành* hoặc đã rời DC tự im; Opex bảo hành chỉ im khi mọi thiết bị đều vậy. Tắt tin gửi kênh + mục Inbox hết hạn; ca đối soát bảo hành và ngày trên trang chi tiết giữ nguyên.
# Tiêu chí hoàn thành (kiểm chứng được)
- [x] Test: mốc 90 / 60 / 30, chạy lại không gửi thêm, quá hạn một tin, kênh lỗi không chặn kênh khác, D3, D9 và quyền; không có lời gọi mạng
- [x] pytest toàn bộ, pyflakes, node --check, ui_audit 1440 + 390, Gate 2, /simplify, /security-review
# Task
| ID | Mô tả | Rủi ro | Trạng thái |
|---|---|---|---|
| T-00 | Bảng + `renewals.py` | Cao | done |
| T-01 | Gửi: `reminders.py`, `notify.py`, nhật ký ở Cài đặt, test | Cao | done |
| T-02 | Lịch hạn, bỏ qua nhắc (API, Inbox, giao diện), sao lưu cấu hình, tài liệu, test | Cao | done |
# Hoãn
Xem mục NH trong HISTORY.md.
