# Kế hoạch
# VC-2 — Khoá chỉ đọc vCenter ngay trong mã (26/12/2026)
Yêu cầu của anh Phú 26/12/2026 14:16 (giờ VN): đọc đầy đủ và sâu nhất thông tin vCenter, chỉ đọc, không tác động ngược; 14:24: sau đó làm bộ đề xuất tối ưu / chẩn đoán lỗi trong tính năng sẵn có; 15:01 chọn "Cả 7 PR, theo thứ tự".
Mục tiêu: dù tài khoản ICO lỡ có quyền ghi hay code sau này viết sai, không lệnh ghi nào rời khỏi ICO; trang Quyền quản trị vCenter cho biết phần nào chưa đọc được.
Merge: mỗi PR chờ anh Phú duyệt.

## Loạt đọc sâu (lộ trình đủ: project files `vcenter-depth/lo-trinh.md`)
| Bước | Nội dung | Trạng thái |
|---|---|---|
| VC-1 | Event thật vào nhật ký, trước / sau khi đổi cấu hình, X02 | done (#465) |
| VC-2 | Khoá chỉ đọc trong code, phần chưa đọc được trên trang quyền | chờ anh Phú duyệt merge |
| VC-3 | Đĩa ảo của VM; đếm đĩa independent, RDM | todo |
| VC-4 | Quy tắc cluster, resource pool; đếm pool có limit, tag | todo |
| VC-5 | Đường host → LUN | todo |
| TV-1, TV-2 | Bộ đề xuất tối ưu / rủi ro trong các trang sẵn có | todo |

## Quyết định
- D1 `readonly.lock(si)` thay `InvokeMethod` trên chính stub sau đăng nhập: bao cả lệnh, đọc thuộc tính thẳng (`Fetch`) và mọi đối tượng giải mã từ trả lời. Không khoá được thì không có kết nối.
- D2 Đảo quyết định cũ (lệnh lạ chỉ ghi log ở bản đầu): chặn ngay mọi thứ ngoài danh sách. Lý do: test chạy mọi bộ đọc qua khoá chứng minh danh sách đủ và không thừa; lệnh bị chặn hiện trên trang.
- D3 Danh sách viết tay ở `readonly.py`, không suy ra từ hằng của bộ đọc: thêm một đường đọc phải sửa file này.
- D4 `ReadOnlyViolation` là RuntimeError: PermissionError là OSError, bộ đọc hiểu nhầm thành mất kết nối và bỏ cả kiểm kê.
- D5 Xoá `_retrieve_lazy`: đọc từng đối tượng, lấy cả cây `config`; các lỗi kích hoạt nó không khỏi được bằng đọc từng đường.
- D6 Đọc alarm lỗi thì `alarms` = None và giữ alarm cũ (trước đây thành "không có alarm").
- D7 `vc_access_state.reads`: phần chưa đọc được + lệnh bị chặn của lần đồng bộ gần nhất. Không có ma trận quyền, không vào PDF / Excel.

## Tiêu chí hoàn thành
- [x] Test trên stub pyVmomi thật: mọi bộ đọc đi qua, tập lệnh gửi đi = đúng danh sách; 21 lệnh / đường đọc cấm bị chặn trước khi gửi; bộ đọc tuỳ chọn bị chặn không mất kiểm kê.
- [x] `pytest tests -q` pass, pyflakes sạch, `ui_audit.js` security/access ở 1440 + 390 px.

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
- Giữ mục *Volume chậm* khi chỉ còn một VM ≥ 20 ms: volume rất đông VM có thể giữ lâu. Xem lại khi có phân bố số thật (cùng dữ liệu LK-5).
- Đổi ghi chú VM có được tính là thao tác trong tỷ lệ thay đổi gây sự cố không: đang tính, xem lại khi có số thật.
- Alarm vCenter giữ lại khi đọc lỗi (VC-2) chưa ghi tuổi dữ liệu; lệnh bị khoá chặn chưa có mục Inbox. Xem sau lượt đồng bộ thật đầu tiên.
