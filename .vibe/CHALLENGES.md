# CHALLENGES (UI11) — Gate 1: BLOCK → đã xử lý
- C-01 [Blocker] Khoá URL `vc` / `host` / `cluster` đã có nghĩa khác: Accepted → `svc` / `scl` / `sh`.
- C-02 [Major] So sánh hash "một lần mỗi deep link" bị phạm vi làm sai: Accepted → `uiPageHash()`.
- C-03 [Major] cluster / host bị trả về 'all' trước khi có dữ liệu: Accepted → giữ tới lần nạp đầu, giá trị không còn thì báo toast.
- C-04 [Major] Hướng dẫn cạnh trang phá focus và bố cục: Accepted → bỏ D8.
- C-05 [Major] Pref lạ bị `_clean_prefs` bỏ: Accepted → `savedViews` có làm sạch + test.
- C-06 [Major] Nhiều coder sửa file chung: Accepted → danh sách file tách nhau, file chung chỉ Opus sửa.
- C-07 [Minor] Bỏ pill làm mất nhãn đọc: Accepted → D9.
- C-08 [Minor] Cùng chủ đề hai mức: Accepted → D12.
## Quyết định khi ghép (trước Gate 2)
- `backup/analysis.py::verdict` đếm nhóm đã gộp: chấp nhận (chỉ câu chữ, không đổi mức).
- Alarm datastore ở Inbox vẫn theo màu vCenter: không đổi (đổi mức kéo theo sự cố + kênh cảnh báo, ngoài phạm vi).
## Gate 2 (vòng 1: PASS WITH CONCERNS ở phần A và B, 0 Blocker) — mọi mục Accepted, đã sửa
- C-09 [Major] Sửa / hoàn tác diễn tập làm đổi người ghi → `PUT /api/dr/drills/{id}` sửa tại chỗ; xoá thì nói rõ không hoàn tác được.
- C-10 [Major] Loại trừ backup bị cắt ở 255 ký tự, hoàn tác đè sửa của người khác → báo lỗi, hoàn tác chỉ gỡ tên vừa thêm.
- C-11 [Major] Rà soát hàng loạt ServiceDesk nhận phiếu chưa đọc được dòng → server trả `lineCount`.
- C-12 [Major] Chèn IP vào `detail` làm hỏng số thập phân → chèn tại chỗ, có test.
- C-13 [Major] Tab Alarm hạ mức alarm đỏ của vCenter → mức dòng giữ theo vCenter (khớp Inbox), mức dung lượng ICO ghi cạnh.
- C-14 [Major] Host mức đỏ mà ghi "Bình thường" → mất kết nối, cảm biến đỏ, trạng thái tổng thể, rồi mới Bình thường.
- C-15 [Major] Esc trong lịch đóng cả form → `uiPopOpen()` dùng chung.
- C-16 [Minor] Sắp ngày ngắn, tổng trong tfoot, giữ dấu chọn, hoàn tác override, chữ ngân sách, SLA có lưu ý hiện ra, bộ lọc quá dài, `data-commit`, giới hạn chờ "Tải lại", thử lại hàng loạt.
- C-17 [Major] Chữ tài chính nằm trong pill 4 mức: Accepted → `spFinTag` ở câu kết luận tài chính.
- C-18 [Major] "Xuất đã chọn" Opex bỏ dòng ngoài bộ lọc: Accepted → xuất thẳng các khoản đã tick.
- C-19 [Major] Đổi ngưỡng backup không có audit: Accepted → `backup.thresholds` ghi trước / sau.
- C-20 [Minor] Hoàn tác diễn tập cũ, NCC gõ gần đúng, trạng thái gia hạn mặc định (giữ như cũ), 404 khi mở lại đề xuất: Accepted.
- C-21 [Minor] Hợp đồng đã ký còn bước kế hiện "theo dõi" ở dòng danh sách: giữ, khớp câu kết luận (không đổi ngưỡng).
- /simplify chưa làm: gom liên kết bỏ qua `[data-sp-skip]`, `asDeclare` thăm dò DOM, helper chạy node trong test, `_maintenance` của Trợ lý sự cố.
## Gate 2 của UI11-b (PASS WITH CONCERNS, 0 Blocker / 2 Major / 5 Minor)
- C-22 [Major] Gắn file vào báo giá trống không tăng row_version: Accepted → `bump_version`, ô tổng đã gõ thì 409 + test.
- C-23 [Major] Mức what-if xấu hơn câu chữ: Accepted → câu nêu thêm mức khi mất 1 host.
- C-24 [Minor] "Tải file" đi vòng qua tên NCC: Accepted → gửi `vendorId` bằng ô file riêng.
- C-25 [Minor] Nút "Vẫn lưu" không khoá khi bấm đúp, chỗ giữ hết hạn, tủ chưa khai điện: Accepted. Sai số nhánh A / B khi sửa thiết bị một nhánh: chấp nhận, chỉ là cảnh báo.
- C-26 [Minor] "Chưa có đơn giá" xét theo đơn giá, Excel để trống ô chi phí: Accepted.
- C-27 [Minor] "Bỏ lọc" ở job chỉ bỏ đúng các chip: Accepted.
