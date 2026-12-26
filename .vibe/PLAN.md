# Kế hoạch
# Đang làm: RV (rà soát 26/12)
Yêu cầu anh Phú 26/12 11:30 "Làm cả hai"; 11:41 "Làm cả 2 PR" trả lời lựa chọn "làm cả hai PR và tự merge khi test, phản biện và rà bảo mật đều đạt" → RV-1 và RV-2 tự merge khi đạt.
| Bước | Người dùng có được | Trạng thái |
|---|---|---|
| RV-1 | Form lớn khi chưa đăng nhập không làm chậm ICO; image chỉ build khi test đạt | review |
| RV-2 | Cổng Owner không lộ tên VM hệ thống khác; sự cố volume đóng đúng lúc; VM chờ 20–50 ms, chập chờn báo mọi kênh, điểm sức khoẻ tính vòng đời ESXi, ngày thanh toán | todo |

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
