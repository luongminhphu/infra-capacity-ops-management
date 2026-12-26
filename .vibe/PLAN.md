# Kế hoạch
# TV-1 — Nguyên nhân chung của nhiều VM (26/12/2026)
Yêu cầu của anh Phú 26/12/2026 14:16 (giờ VN): đọc đầy đủ và sâu nhất thông tin vCenter, chỉ đọc, không tác động ngược; 14:24: sau đó làm bộ đề xuất tối ưu / chẩn đoán lỗi trong tính năng sẵn có; 15:01 chọn "Cả 7 PR, theo thứ tự"; 17:08: được chạy song song nhiều agent khi không trùng, không xung đột.
Mục tiêu: nhiều VM chậm vì cùng một resource pool hoặc cùng một host mất đường tới LUN thì ICO chỉ ra một nơi cần xử lý, ở Hiệu suất VM và Trợ lý sự cố.
Merge: mỗi PR chờ anh Phú duyệt. Kế hoạch đủ: project files `vcenter-depth/tv1-ke-hoach.md`. Quyết định: HISTORY.md mục TV-1.

## Loạt đọc sâu (lộ trình đủ: project files `vcenter-depth/lo-trinh.md`)
| Bước | Nội dung | Trạng thái |
|---|---|---|
| VC-1 | Event thật vào nhật ký, trước / sau khi đổi cấu hình, X02 | done (#465) |
| VC-2 | Khoá chỉ đọc trong code, phần chưa đọc được trên trang quyền | done (#466) |
| VC-3 | Đĩa ảo của VM; đĩa ngoài backup VMware, IOPS limit | done (#467) |
| VC-4 | Quy tắc cluster, HA từng VM, limit của resource pool | done (#468) |
| VC-5 | Đường host → LUN | done (#470) |
| ML | Quy tắc cấu hình mạng host bị lệch (X12–X14, Đối soát) | done (#472) |
| TV-2a | Dọn rác xong bớt được mấy host, nối sang Mô phỏng capacity | done (#469) |
| TV-1 | Nguyên nhân gốc chung của nhiều VM: resource pool, đường tới storage | done (#471) |
| TV-2b | Hồ sơ hệ thống gom điểm hỏng đơn | done (#473) |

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
- TV-2b: mục "host còn một uplink" (X13, đã có ở main từ #472) chưa nối vào `owners/spof.py`; chuyển trạng thái lượt đối soát (`xcheck.paused`) sang `correlation/engine.py` khi có nơi thứ hai cần đọc.
- ML: X13 cho link chập chờn dưới 30 phút; trần thời gian giữ phát hiện của host bảo trì lâu (chung với X10): xem khi có số thật.
- VC-5: đếm đường theo HBA, so số đường giữa các host, bỏ CHECK mã quy tắc trong DB, khai "một mục Inbox mỗi máy" trên `Rule` thay `XCHECK_PER_CI`: chỉ làm khi thêm quy tắc mới hoặc có số thật.
- TV-1: nguyên nhân gốc ở uplink vật lý. ICO chỉ có tỷ lệ rớt gói cả VM, không có số đo từng card; làm khi đọc thêm counter `net` của host.
- VC-4: reservation / shares, luật thứ tự khởi động VM, tag (cần ngoại lệ REST mới); mức X08 / X11: xem lại sau lượt đồng bộ thật.
- Đổi `VmSnapshot.datastore` sang datastore chứa nhiều dữ liệu nhất: ảnh hưởng tầng Showback và biểu đồ capacity, cần quyết định riêng.
- Giữ mục *Volume chậm* khi chỉ còn một VM ≥ 20 ms: volume rất đông VM có thể giữ lâu. Xem lại khi có phân bố số thật (cùng dữ liệu LK-5).
- Đổi ghi chú VM có được tính là thao tác trong tỷ lệ thay đổi gây sự cố không: đang tính, xem lại khi có số thật.
- Alarm vCenter giữ lại khi đọc lỗi (VC-2) chưa ghi tuổi dữ liệu; lệnh bị khoá chặn chưa có mục Inbox. Xem sau lượt đồng bộ thật đầu tiên.
