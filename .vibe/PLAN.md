# KB: khung chung cho báo cáo và email
Mọi PDF, Excel, email của ICO dùng một khung: logo, tiêu đề, mã tài liệu + phiên bản, người lập, thời điểm số liệu, mức phân loại, số trang; ô ký cho tài liệu cần ký.
Uỷ quyền: anh Phú 26/12/2026 00:08 "Toàn bộ, chia 4 PR"; 00:11 "Dùng làm mặc định"; 00:29 "Tự động chạy xuyên suốt đêm thực hiện tất cả các task rồi merge vào main mà không cần chờ tôi phê duyệt".
Ngoài phạm vi: bố cục Biên bản kiểm kê, tờ trình Word, trang ISO 27001, số liệu trong báo cáo, theme web.

| PR | Nội dung | Trạng thái |
|---|---|---|
| KB-1 | Sổ mã tài liệu + phân loại (`documents/`), khung chung cho 48 PDF, bảng ở Cài đặt → Thương hiệu | done #446 |
| KB-2 | Khung chung cho mọi Excel (`excel_style.to_bytes(wb, frame(key))`) | done #447 |
| KB-3 | Khung chung cho mọi email (`shared/mail_frame.py`, logo CID) | done #448 |
| KB-4 | Báo cáo tháng: Việc cần quyết định, sự cố 6 tháng, danh sách gọn; ô ký theo vai trò | xong, chờ merge |

Quyết định
- D1 Bảng `controlled_document` chỉ giữ dòng admin đã sửa; mặc định ở `documents/registry.py`; `documents.service.listing(db)` gộp hai phần (trang ISO 27001 đọc hàm này, thêm cột sau).
- D2 `frame(key)` đọc cả bảng + logo một lần, cache 60 giây, lỗi DB thì dùng bản cũ rồi mới tới mặc định: báo cáo không bao giờ hỏng vì sổ. Hàm chạy trong `workers.run` nhận dict, không gọi `frame`.
- D3 Mã trùng → 409; mã mặc định đã bị admin gán cho tài liệu khác thì in dòng chấm. Mã không ép tiền tố, để HSC đặt mã riêng.
- D4 Mức phân loại chỉ là nhãn, không đổi quyền tải. Phiên bản 0.1 = chưa ban hành; admin tự tăng, mỗi lần sửa có audit.
- D5 Mã / phiên bản / logo người dùng nhập ở Sizing và số biên bản kiểm kê thắng sổ.
- D6 Không ghi "đạt chuẩn ISO 27001" lên tài liệu; dòng "Liên quan ISO/IEC 27001:2022: …" để thread ISO 27001 làm vì họ giữ bảng ánh xạ.

Kiểm: `pytest` cả `-m slow` (mỗi trang ≥ 85 %), mã + phân loại + số trang trên mọi file, Gate 2, /simplify, /security-review mỗi PR.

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
| LK-3 | Chiều ngược: VM nào tạo tải lên volume (IOPS, thông lượng mỗi VM), VM ồn ào, lịch sử từng volume | — |
| LK-4 | Đưa vào Sự cố / Inbox / Trợ lý sự cố: gom theo volume, mảng gốc; cảnh báo sớm | — |

LK-1, LK-2 đã xong, quyết định còn hiệu lực ở HISTORY.md. Mỗi bước sau cần Gate 1 riêng.

# Hoãn
- Đổi `VmSnapshot.datastore` sang datastore chứa nhiều dữ liệu nhất: ảnh hưởng tầng Showback và biểu đồ capacity, cần quyết định riêng.
- Độ trễ theo datastore NFS ở phía ESXi (counter `datastore.*`): LK-3 cùng số đo theo VM.
- Sổ CI nhiều datastore / nhiều volume, LUN → FlexVol: LK-4, cùng lúc sửa X04 (giao khác rỗng), chặn `_Correlator` nối hai datastore qua một VM, `_ds_storage` trả danh sách, ghi chú SLA hồi tố; để ý VM proxy backup hot-add.
