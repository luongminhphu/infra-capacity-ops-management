# Kế hoạch
# DT — Diễn tập khôi phục "Đạt" phải có RTO và biên bản (26/12/2026)
Anh Phú 26/12/2026 13:31 (giờ VN), project chat: "1. Không, 2. Có" (1: SLA / điểm sức khoẻ không tính datastore phụ và volume dùng chung; 2: "Đạt" bắt buộc RTO và biên bản).
Merge: chờ anh Phú duyệt PR này.
Quyết định và việc còn mở: mục DT ở HISTORY.md.
## Ngoài phạm vi
Đổi schema / CHECK, sửa dòng cũ, đổi cách tính (dr/rules, outage, ransomware, evidence).
## Tiêu chí hoàn thành
- [x] Ghi / sửa "Đạt" thiếu RTO hoặc biên bản → 422 và form chặn tại ô; bản cũ còn thiếu sửa được, hoàn tác sửa / xoá về đúng từng cột, một lần.
- [x] `pytest tests -q` pass, pyflakes sạch, `ui_audit.js` ở 1440 + 390 px.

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
