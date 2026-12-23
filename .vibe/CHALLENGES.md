# CHALLENGES — DL1
# Gate 1 (23/12): PASS WITH CONCERNS, 0 Blocker
- F1 [Major] "Hết bảo hành" lệch `catalog`: Accepted → `dc_assets.cover_of` dùng chung, thêm cột *Không mua bảo hành*
- F2 [Major] phạm vi do trình duyệt khai, dữ liệu trang cũ: Accepted → `dcExport` tải lại sổ trước khi lấy id; máy chủ ghi "N trên M dòng"; nhãn *Bộ lọc*; giữ thứ tự `listing`
- F3 [Major] 20.000 id mất 37 giây: Accepted → trần 5.000, `workers.run`, dùng chung đối tượng style (5.000 dòng: 7 giây ở tiến trình riêng)
- F4 [Major] mất nhật ký: Accepted → `dc_assets.list.download`
- F5 [Minor] Accepted: sửa câu Giải thích, test từng ca `evaluate`
- F6 [Minor] Accepted: cột *Tủ rack*, vị trí tính cả tủ, bảng thiếu đếm theo dòng, `qty or 1`
- F7 [Minor] Accepted
- Q1 xuất toàn sổ từ Trung tâm báo cáo: Rejected (đã có báo cáo Danh mục; file này theo bộ lọc của trang). Q2 thiết bị đã thanh lý: theo ô chọn trên trang
# Gate 2 (23/12): PASS WITH CONCERNS, 0 Blocker
- F1 [Major] dòng *Thành phần* in tuổi / bảo hành riêng: Accepted → "Theo thiết bị cha", để trống ngày và tuổi
- F2 [Major] *Dùng tiếp* quá ngày xem lại không nói quá hạn: Accepted → "quá hạn xem lại từ …", sửa câu CẢNH BÁO, thêm test
- F3 [Major] `dcLoad` lỗi làm hỏng trang: Accepted → chỉ đọc lại `listAssets`, lỗi thì giữ nguyên trang (đã thử ngắt mạng trên trình duyệt)
- F4 ô thanh lý hiện 0, F5 chữ "HN", F6 test quyền bằng user thật: Accepted. F7: tên dự phòng Accepted; tô màu theo chữ mức và câu báo vượt 5.000 dòng Rejected (hiếm, vô hại)
- Q1 cột NCC tuỳ quyền người xuất: giữ, nêu trong tài liệu. Q2 Accepted: nhật ký ghi thêm bộ lọc
