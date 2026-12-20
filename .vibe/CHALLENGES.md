# CHALLENGES — DX-9 Nhà cung cấp chuẩn cho thiết bị DC (21/12)
Gate 1 (Fable): PASS WITH CONCERNS, không Blocker. Schema additive FK, khôi phục cấu hình (sorted_tables), hai pod: không vấn đề.
- F1 [Major] gợi ý lấy cả khoản Dự kiến / hết hạn / đã ngừng → Accepted: chỉ khoản `status == "active"` phủ hôm nay (start ≤ hôm nay ≤ end) có `vendorId`; xét bảo hành phần cứng trước, không có khoản nào như vậy thì license; các khoản hợp lệ cùng nhóm có > 1 NCC khác nhau → không gợi ý. Test Dự kiến / stopped / hết hạn → không.
- F2 [Major] nghĩa của `vendor_id`, lệch dần với Opex → Accepted một phần: giữ cột (nghĩa = NCC phụ trách thiết bị do admin chốt; thẻ chủ SP đang mở), áp gợi ý chỉ điền ô trống, không ghi đè; `listing` trả `vendorMismatch` (tên NCC của khoản đang hiệu lực) khi NCC đã gán không nằm trong tập NCC các khoản Opex đang hiệu lực → khung chi tiết hiện "Khác NCC hợp đồng đang hiệu lực: …". Không tốn truy vấn thêm.
- F3 [Major] nhập lại Excel đổi tên làm mất `vendor_id` → Accepted: `vendor_id` vào `_CARRIED` + điều kiện carry; test.
- F4 [Minor] Chi phí tắt vẫn ghi / dry-run lộ NCC → Accepted: form, sửa hàng loạt, apply-suggestions có `vendorId` mà không `_opex_detail` → 403 (form: bỏ qua khoá thì giữ nguyên; gửi khoá khi không quyền → 403).
- F5 [Minor] danh sách NCC trong listing thừa → Accepted: form nạp từ meta Chi phí (`api.spend.meta` hoặc tương đương), ô chọn ẩn NCC `active = False` / `status = blocked` trừ giá trị đang gán; validator chỉ kiểm tồn tại.
- F6 [Minor] audit chỉ 50 mẫu, thứ tự không ổn định → Accepted: audit `dc_assets.vendor_apply` ghi đủ `{id: vendorId}`; luật F1 không phụ thuộc thứ tự (mơ hồ → không gợi ý).
- Q2 Nhân bản mang theo NCC: có. Q3 hồ sơ NCC: `devices` = thiết bị chưa thanh lý, không phải thành phần trong (`exclude_components`), ≤ 100 + `deviceCount` cùng điều kiện.
- A1 demo có Opex active có NCC trùng serial demo? → kiểm khi chạy DEMO. A2 dòng kế hoạch `warranty` đoán "Dell": F1 đã chặn (chỉ khoản active do người tạo / duyệt).

Gate 2 (Fable): PASS WITH CONCERNS, không Blocker. Quyền đọc / ghi NCC, nhân bản, XSS, N+1, schema: không vấn đề.
- G2-F1 [Major] khoản `renewed` còn phủ hôm nay bị bỏ → Accepted: hằng chung `dc_assets.LIVE_OPEX = ("active", "renewed")` (thay `dc_profile.COUNTED`), dùng cho gợi ý + `vendorMismatch`; Q1: NCC của kỳ đang phủ hôm nay (kỳ cũ `renewed`), kỳ mới bắt đầu thì hiện Lệch Opex. Test: renewed → gợi ý, renewed bảo hành thắng license, kỳ cũ hết + kỳ mới bắt đầu → NCC mới.
- G2-F2 [Minor] D7 chưa có test → Accepted: thiết bị B3 mang `vendor_id` trong `test_config_backup_restore` (round-trip + assert tên NCC).
- G2-F3 [Minor] `wipe()` xoá bảng dùng chung → Accepted: chỉ xoá Opex `OPX-T-%` + NCC của test.
- G2-F4 [Minor] xem trước / áp dụng tính hai lần → Rejected: áp dụng chỉ điền ô trống, audit đủ cặp; giữ.
- G2-F5 [Minor] `api.spend.meta()` nối tiếp → Accepted: vào cùng `Promise.all` (chỉ admin), bỏ kết quả khi không `opexDetail`.
- G2-A1 JOIN tủ → Accepted: test có thiết bị trong tủ + assert `rackName`.
