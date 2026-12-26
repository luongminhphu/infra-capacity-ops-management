# Kế hoạch
# VC-1 — Nhật ký thay đổi: đọc đúng event thật, ghi rõ trước / sau, không lưu bí mật (26/12/2026)
Yêu cầu của anh Phú 26/12/2026 14:16 (giờ VN): đọc đầy đủ và sâu nhất thông tin vCenter, chỉ đọc; 14:24: sau đó làm bộ đề xuất tối ưu / chẩn đoán lỗi trong tính năng sẵn có; 15:01 chọn "Cả 7 PR, theo thứ tự".
Mục tiêu: *Đổi cấu hình VM* cho biết đổi gì, từ bao nhiêu sang bao nhiêu; không giữ chữ tự do của VM; Trợ lý sự cố và "Vì sao VM chậm" không đổ lỗi cho việc sửa ghi chú.
Merge: mỗi PR chờ anh Phú duyệt.

## Loạt đọc sâu (lộ trình đủ: project files `vcenter-depth/lo-trinh.md`)
| Bước | Nội dung | Trạng thái |
|---|---|---|
| VC-1 | Event thật vào nhật ký, trước / sau khi đổi cấu hình, X02 | review |
| VC-2 | Khoá chỉ đọc trong code (quan sát rồi chặn), trang quyền đang có, đếm lời gọi | todo |
| VC-3 | Đĩa ảo của VM | todo |
| VC-4 | Quy tắc cluster, resource pool | todo |
| VC-5 | Đường host → LUN | todo |
| TV-1, TV-2 | Bộ đề xuất tối ưu / rủi ro trong các trang sẵn có | todo |

## Ngoài phạm vi
Đọc lùi event trước lúc nâng cấp; các bước VC-2 trở đi.

## Quyết định
- D1 `vcenter/vm_changes.py` thuần: chỉ các trường cho phép. Không bao giờ lưu `fullFormattedMessage` của event đổi cấu hình, extraConfig, annotation.
- D2 Một giá trị được ghi khi `configSpec` (có kiểu) và `configChanges.modified` (chữ) khớp giá trị mới: chữ có thể bị giả qua guestinfo, spec có thể gửi lại giá trị cũ. Không có chữ thì chỉ ghi giá trị mới.
- D3 `changeState` resource / other / unknown nằm trong `detail` (không thêm cột). other: tin cậy thấp ở Trợ lý sự cố, bỏ khỏi *tăng tải* và *Vì sao VM chậm*.
- D4 Không cần viết lại dòng cũ: `parse` từ G6 luôn so tên lớp sai nên chưa từng lưu event thật nào, bí mật chưa vào database.
- D5 X02 cần từ 2 VM trên cùng một máy.
- D6 Phát hiện khi viết test bằng đối tượng pyVmomi thật: tên lớp là `vim.event.X` nên `parse` bỏ mọi event thật từ G6; hai event bảo trì sai tên; HA host lỗi nằm ở `failedHost`; thiếu `DrsVmPoweredOnEvent`. Sửa hết; bỏ `AlarmStatusChangedEvent` (không nơi nào dùng, nhiều dòng nhất).
- D7 Host mất kết nối khi đang bảo trì không mở sự cố. File bằng chứng A.8.32 ghi tối đa 50.000 thay đổi mới nhất, nói rõ khi cắt.

## Tiêu chí hoàn thành
- [ ] Test với `vim.event.*` thật: mọi loại đang theo dõi có trong pyVmomi, trước / sau, giả mạo qua guestinfo, giá trị gửi lại, đĩa, card.
- [ ] `pytest tests -q` pass, pyflakes sạch, `ui_audit.js` incidents/changes ở 1440 + 390 px.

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
- Số SLA và điểm sức khoẻ theo datastore phụ, và sự cố ở volume dùng chung: đổi số đã báo cáo, cần quyết định riêng.
- RTO / số phút bắt buộc khi diễn tập khôi phục: chờ anh Phú quyết.
- Giữ mục *Volume chậm* khi chỉ còn một VM ≥ 20 ms: volume rất đông VM có thể giữ lâu. Xem lại khi có phân bố số thật (cùng dữ liệu LK-5).
