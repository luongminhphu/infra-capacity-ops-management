# Đang làm: ISO-5, mục ISO 27001 theo việc hằng ngày của IT Infra Manager
Mở mục ISO 27001 là thấy ngay phải làm gì hôm nay, bấm một lần tới đúng chỗ làm; một mình vận hành vẫn đóng được việc mà hồ sơ ghi đúng là chưa có người kiểm tra độc lập.
Yêu cầu: anh Phú 26/12/2026 11:21 (giờ VN), project chat: "ISO 27001 chủ yếu làm cho góc nhìn người khắc phục (vận hành) là tôi, nên chỉ cần tập trung các công cụ và hệ thống kiểm soát cho người vận hành (IT Infra Manager)".
Merge: chưa có uỷ quyền riêng cho bước này, hỏi khi xong.

## Ngoài phạm vi
Không bỏ gói bằng chứng, báo cáo kỳ, trang Biện pháp / Tài liệu, không xoá dữ liệu đã ghi. Không thêm nguồn dữ liệu, không thêm email nhắc.

## Quyết định
- D1: tab đầu `iso-overview` = **Việc cần làm**, nhóm quyền `iso`; phần cần `audit` chỉ hiện khi có quyền đó. Thứ tự: Việc cần làm · Khắc phục · Lịch định kỳ · Biện pháp · Tài liệu.
- D2: trang ghép `listActions` + `listSchedule` + `listDocuments`, không thêm endpoint. Bảng dưới là biện pháp còn thiếu của quý hiện tại, có KP đang mở thì hiện mã KP thay nút ghi mới.
- D3: tỷ lệ biện pháp và vòng quản lý vào khối gập cuối trang; chọn kỳ và xuất ở trang Biện pháp.
- D4 (thay quy tắc hai người của ISO): người ghi khắc phục được tự kiểm tra. `iso_action.self_checked_on` (cột `status` vẫn `done`), `iso_action_log.self_check`; `actions.state()` = `self`, nhãn "Đã đóng, tự kiểm tra". Chỉ tài khoản khác (id, username, email) mới thành `verified`.
- D5: báo cáo kỳ đếm và liệt kê riêng điểm tự kiểm tra, tính theo ngày tự kiểm tra, kể cả khi sau kỳ đã có người khác kiểm tra.
- D6: form điền sẵn tên người đang đăng nhập và hạn + 30 ngày; thêm 3 gợi ý việc định kỳ.

## Tiêu chí hoàn thành
- [ ] Test: tự kiểm tra → `verified` + `self_checked`; đổi username vẫn nhận ra; người khác xác nhận → bỏ cờ, nhật ký giữ; người khác không đạt → mở lại; Excel và báo cáo kỳ ghi đúng chữ; báo cáo quý cũ in lại không đổi thành có kiểm tra độc lập.
- [ ] Trang ở 1440 + 390 px không cuộn ngang; ui_audit sạch; hướng dẫn, CLAUDE.md cập nhật; full test, pyflakes, rà gọn, rà bảo mật, Gate 2 trên bản cuối.

| Task | Rủi ro | Trạng thái |
|---|---|---|
| T-1 tự kiểm tra (schema, server, Excel, báo cáo kỳ, giao diện) | Cao | review |
| T-3 trang Việc cần làm, thứ tự tab, điền sẵn | TB | review |
| T-4 hướng dẫn, CLAUDE.md | Thấp | review |

# Chờ lượt: phần còn lại của LK
LK: liên kết VMware ↔ storage để chẩn đoán (app → VM → ESXi / datastore → volume → mảng)
Yêu cầu của anh Phú 25/12/2026: dữ liệu VMware và Pure / NetApp liên thông hai chiều, có hệ quả, chỉ ra điểm nghẽn để tìm nhanh nguyên nhân. Bỏ tầng SAN switch (và Xormon):
tiêu chí chọn việc là quan hệ, tác động, nguyên nhân để ra quyết định, không thành hệ thống monitoring thuần tuý.
Uỷ quyền merge: anh Phú viết trong thread này 26/12/2026 00:08 (giờ VN) "Tự duyệt PR và merge vào main mà không cần hỏi lại tôi" → LK-1 tự merge khi test, Gate 2 và security review đạt.
26/12/2026 00:29 (giờ VN), project chat: "Tự động chạy xuyên suốt đêm thực hiện tất cả các task rồi merge vào main mà không cần chờ tôi phê duyệt" → LK-2, LK-3, LK-4 mỗi bước một PR, tự merge khi Gate 2, test và security review đạt.

| Bước | Người vận hành có được | Trạng thái |
|---|---|---|
| LK-1 | Chuỗi đủ hai chiều + đoạn chậm nằm ở đâu (mảng / giữa host và mảng / hàng đợi ESXi), có số đo | done |
| LK-2 | Sơ đồ quan hệ hệ thống → VM → host / datastore → volume → mảng trên một trang, tô điểm nghẽn | done |
| LK-3 | Chiều ngược: VM nào tạo tải lên volume (IOPS, thông lượng mỗi VM), VM ồn ào, lịch sử từng volume | done |
| LK-4a | Sổ CI: mọi datastore của VM, mọi volume của datastore, LUN → FlexVol, tác động đúng | done |
| LK-4b | Sự cố / Inbox / Trợ lý sự cố: gom theo volume, mảng gốc | done |
| LK-5 | Cảnh báo sớm theo độ trễ volume | chờ ≥ 2 tuần lịch sử LK-3 thật |

LK-1 → LK-4b đã xong, quyết định còn hiệu lực ở HISTORY.md. LK-5 cần Gate 1 riêng.

# Hoãn
- Đổi `VmSnapshot.datastore` sang datastore chứa nhiều dữ liệu nhất: ảnh hưởng tầng Showback và biểu đồ capacity, cần quyết định riêng.
- Số SLA và điểm sức khoẻ theo datastore phụ: đổi số đã báo cáo, cần quyết định riêng.
- Giữ mục *Volume chậm* khi chỉ còn một VM ≥ 20 ms: volume rất đông VM có thể giữ lâu. Xem lại khi có phân bố số thật (cùng dữ liệu LK-5).
