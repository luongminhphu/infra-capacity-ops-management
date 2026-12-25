# CHALLENGES — NH
## Gate 1 lượt 1 (fable-critic, 25/12): PASS WITH CONCERNS, 0 Blocker / 5 Major / 6 Minor
- F1 Accepted (T-02): email không có người nhận nào cho một dòng thì ghi lỗi rõ lý do, không ghi `sent`; test.
- F2 Accepted, chọn (a): kênh, mốc, nhật ký đều thuộc module Chi phí; module tắt thì không nhắc. Ghi vào D1 và hướng dẫn.
- F3 Accepted (T-02): Teams và Telegram chia phần như Discord; test 150 dòng.
- F4 Accepted: Opex quá hạn ghi ở bảng mới, source `opex`, ref = id. Quét `pending` treo, thoát sớm, truy vấn hạn, API nhật ký + gửi lại (`kind` + id) tính cả hai bảng. Test chỉ có entitlement, không có Opex.
- F5 Accepted (T-01): dùng `warranty.servers` + `dell_coverage` và bộ lọc nguồn của `vclicense`; entitlement chỉ `owned`.
- F6 Accepted: kiểm `ome.py`; Dell không gửi tin quá hạn (WCRT ở nguồn `asset` đã báo máy quan trọng) → D5 chỉ áp dụng Opex, entitlement, vSphere. Đóng luôn Q2.
- F7 Accepted: ref = `key_id` toàn cục, hạn = min; dòng che ghi “nhiều key”.
- F8, F10, F11 Accepted: agenda qua `renewals.due`; `expires_at` đổi sang ngày VN; D3 dùng `warranty._opex`, chỉ tính khi có máy trong cửa sổ.
- F9 Accepted: `renewal_reminder_log` và `renewal_mute` cùng nhóm sao lưu với `spend_reminder_log`; test khôi phục, kiểm A1.
- Q1 Accepted: hướng dẫn ghi rõ M365, WatchGuard, Pure, server không phải Dell cần khoản Opex.
- A2: kiểm trên vCenter thật. A3: ghi vào hướng dẫn.

## Gate 1 lượt 2, phần D10 (fable-critic, 25/12): PASS WITH CONCERNS, 0 Blocker / 4 Major / 4 Minor
- G1 Accepted: đã sửa D10, không ẩn ca đối soát (đóng Q4).
- G2 Accepted: quyền `nocover` giữ như hiện nay. Endpoint mute dùng `get_current_user`, kiểm quyền theo `source` và `ref` có thật ở server; test 403 (Biên tập Chi phí + `dell`; owner). Khi PQ (ma trận phân quyền) đã merge thì theo cơ chế quyền của PQ.
- G3 Accepted, mỗi ca một test: chỉ nhóm `hw_warranty`; serial không khớp sổ hoặc khoản không có thiết bị → vẫn nhắc; `removed` tính là không cần gia hạn; `nocover` xét `extended_until(a, today)`.
- G4 chọn (b), mute vĩnh viễn: đúng lời chủ sản phẩm và điều đã báo. Lưu `end_date` lúc bỏ qua; khi hạn nay đã dời về sau, danh sách và trang chi tiết hiện “bỏ qua từ …, lúc hạn là …”.
- G5, G7 Accepted: hướng dẫn ghi khi nào dùng *Ngừng* / *Không mua bảo hành* / *Bỏ qua nhắc*; test nhập lại Excel giữ `nocover`.
- G6 Accepted: đang mute thì không tạo dòng log.
- G8 Accepted: sao lưu cấu hình, `inbox.changed()`, escape lý do, không đưa lý do vào tin, Lịch hạn lọc theo quyền.
- Q3: không hỏi lại; thiết kế bao cả Inbox tuổi thiết bị (`nocover` sẵn có) lẫn tin gửi kênh.
Gate 1 đã đủ 2 lượt, không còn Blocker.
