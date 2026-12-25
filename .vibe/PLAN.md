# Mục tiêu
UI13: làm nốt 6 góp ý còn lại của đợt critique (chủ sản phẩm chọn trên thẻ 25/12/2026 18:33). Một PR, tự merge (uỷ quyền 24/12 23:15), không chấm lại.
# Ngoài phạm vi
Đổi công thức / ngưỡng; hoàn tác cho thao tác xoá khác; tách trang Cài đặt; cột mới trong PDF / Excel của DR.
# Ràng buộc & quyết định
- D1 Lý do không duyệt: cột `proposals.reject_reason` VARCHAR(500) nullable (additive). `POST /status/reject` nhận body tuỳ chọn `{reason}` (frontend cũ gọi không body vẫn chạy); giao diện bắt buộc nhập. Chi tiết hiện lý do khi `rejected` và khi mở lại (`draft`); trình lại thì xoá. Ghi vào audit.
- D2 Hoàn tác xoá (kế hoạch nháp, thiết bị DC): trước khi xoá, chụp các dòng vào `cache_entry` khoá `undo.<loại>.<id>` (bảng có sẵn, không lộ ra trang audit / MCP / file sao lưu). `POST /api/spend/plans/{id}/restore` (Chi phí editor), `POST /api/assets/dc/{id}/restore` (admin): cùng id cũ, trong 24 giờ, một lần (DELETE dòng chụp có điều kiện = giành quyền), chỉ dùng dữ liệu phía server. Trùng (năm + phiên bản, serial, id đã dùng) hoặc FK đã mất → 409, không ghi gì. Thiết bị: gắn lại liên kết Capex còn dự án và thiết bị con đang không có cha. Dòng chụp quá 24 giờ bị dọn ở lần xoá sau.
- D3 Đóng sự cố: server từ chối 400 khi mức VƯỢT NGƯỠNG + còn sự kiện đang mở + không có ghi chú (gửi kèm hoặc đã lưu). Mức / trường hợp khác vẫn để trống được. `resolve` với ghi chú trống thì giữ ghi chú cũ. Giao diện (đóng một, đóng nhiều, từ Trang chủ) hỏi trước bằng `uiPrompt({required})`.
- D4 DR: mỗi VM thêm `lastSuccessAt` (job backup thành công mới nhất, một truy vấn theo lô); trang dùng lại `bkCatalogGap` của trang Client & RPO để ghi chỗ lệch ở dòng VM, dòng hệ thống và câu kết luận. Không đổi mức.
- D5 Báo giá: "đã nhận" = có file hoặc có dòng hàng, một định nghĩa ở mọi nơi; tab / danh sách / hồ sơ NCC ghi "N đã mời · M đã nhận".
- D6 Cài đặt: AI tắt thì khối dùng + tác vụ gập; lỗi hạn mức hiện trên ô; Cảnh báo: "Mọi kênh" là lựa chọn rõ ràng, dòng nhóm thẳng hàng; Người dùng: hạn link mời dưới tên.
- D7 Mất điện: mở lại trang (không tham số) trong cùng tab trình duyệt thì về lần chạy gần nhất.
- D8 Bản vẽ tủ: khối U trống dài gập thành một dải "U13–42 trống" bấm để mở; thước U giữ đúng số. Timeline: bỏ tên vùng trên hình (chú giải đã có), nhãn mốc sát nhau thì so le.
# Tiêu chí hoàn thành (kiểm chứng được)
- [ ] Test có số liệu cho D1–D5; pytest toàn bộ pass (trừ ca phụ thuộc thứ tự có sẵn); pyflakes, node --check sạch
- [ ] 99 trang ở 1440 + 390 px không lỗi JS, không cuộn ngang; đi hết luồng xoá → hoàn tác, từ chối, đóng sự cố trên trình duyệt
# Hoãn
(không)
