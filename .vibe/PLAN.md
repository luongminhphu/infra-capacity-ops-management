# Đang làm: ISO, khung vận hành theo ISO/IEC 27001:2022
Người vận hành và kiểm toán thấy trên một mục của ICO: biện pháp nào của Phụ lục A có bằng chứng trong kỳ, còn thiếu gì, tài liệu nào quá hạn rà soát, việc định kỳ nào tới hạn, điểm khắc phục nào đang mở.
Thiết kế: https://claude.ai/artifact/1g5JF4FMwq6gsqg3FyaJzz, mẫu ở project files `iso-27001/`.
Uỷ quyền: anh Phú chọn "Cả 4 bước, lần lượt" và "SharePoint, ICO giữ link" (26/12/2026 00:13). 26/12/2026 00:29, project chat: "Tự động chạy xuyên suốt đêm thực hiện tất cả các task rồi merge vào main mà không cần chờ tôi phê duyệt" → ISO-1 đến ISO-4 mỗi bước một PR, tự merge khi Gate 2, test và security review đạt.

# Ngoài phạm vi
Chính sách, đánh giá rủi ro, SoA (điều khoản 4 đến 6). ICO không kết luận "đạt chuẩn", không chép nguyên văn tiêu chuẩn, không tự đặt mã tài liệu, không giữ file tài liệu. Không gọi hệ thống nguồn nào (chỉ đọc DB của ICO).

# Quyết định
- D1: mục mới "ISO 27001" (khoá `iso`) trong Tài sản & Tuân thủ, tab Tổng quan · Biện pháp (ISO-1) · Tài liệu (ISO-2) · Lịch định kỳ (ISO-3) · Khắc phục (ISO-4).
- D2: Tổng quan + Biện pháp dùng nhóm quyền `audit` (có quyền vCenter). Từ ISO-2 thêm nhóm `iso` ("ISO 27001: tài liệu, lịch, khắc phục"), mặc định Vận hành / Kỹ thuật / Kiểm toán = Xem, Tài chính = Không; ghi qua `access.require_operate`. Tổng quan chỉ hiện khối của nhóm `iso` khi người đọc có quyền đó.
- D3: 28 dòng là dữ liệu tĩnh ở `evidence/catalog.py` (mã, tên diễn đạt lại, giới hạn, phần ngoài ICO, trang liên quan, `basis` period / snapshot, nguồn dữ liệu); trạng thái kỳ tính từ builder của gói: `out` · `gap` (kèm câu `missing`) · `error` (không đọc được) · `have`. Trang và gói dùng CÙNG hàm, `files` là hàm gọi sau nên trang không dựng PDF (C-01, C-03).
- D4: nhãn trạng thái là "Có bằng chứng" / "Còn thiếu" / "Làm ngoài ICO" (uiTag trung tính), không phải 4 mức; "Có bằng chứng" luôn kèm dòng giới hạn.
- D5: `overview` cache trong tiến trình 5 phút theo kỳ, khoá dựng một lần; hiện giờ tính. Gói luôn tính mới.
- D6: file mới trong gói không mang tiền, webhook, địa chỉ nhận, mật khẩu. A.5.22 theo D11.
- D7 (ISO-2): bảng riêng `iso_document` cho tài liệu ngoài ICO; trang ghép thêm `documents.service.listing()` chỉ đọc (mẫu báo cáo ICO, sửa ở Cài đặt → Thương hiệu). Mã trùng mã báo cáo bị từ chối (C-05).
- D8 (ISO-3): việc "ICO tự ghi" khai trong code, ngày làm gần nhất và hạn suy ra từ bảng không bị xoá theo thời hạn; hạn = hạn sớm nhất của mọi đối tượng trong việc (C-07). Việc "người làm ghi" ở bảng `iso_task` + `iso_task_log` (chỉ thêm, sửa bằng dòng huỷ).
- D9 (ISO-4): người kiểm tra hiệu quả khác người ghi đã khắc phục, chặn ở server.
- D10: nhắc hạn qua Inbox (nguồn `iso`) + Lịch hạn; không thêm email riêng.
- D11: gói bằng chứng là phạm vi riêng: ai có `audit` thấy đủ mọi biện pháp, kể cả phần lấy từ Cài đặt và mục ISO, file mới đã bỏ tiền, mã hợp đồng, email, bí mật, chi tiết trước / sau của nhật ký. A.5.22 chỉ gom theo nhà cung cấp.

# Tiêu chí hoàn thành
- [x] ISO-1 (#450): `overview(kỳ)` và gói cùng kỳ cho cùng facts / empty / missing mỗi control (test); mở trang không gọi builder PDF / Excel nào (test); 25 dòng trong phạm vi, 23 có mục trong gói (A.5.28 chờ ISO-4, A.5.37 chờ ISO-2); vai trò không có `audit` nhận 403.
- [x] ISO-2: xuất Excel rồi nhập lại không đổi, không thêm dòng (test); link chỉ nhận https; tài liệu quá hạn hiện ở Inbox + Lịch hạn; A.5.37 có bằng chứng.
- [x] ISO-3: một diễn tập (đạt hoặc đạt một phần) mới tự dời hạn việc diễn tập (test); việc tay ghi hoàn thành → hạn kế = ngày làm + chu kỳ.
- [ ] ISO-4: điểm quá hạn hiện ở Inbox; tự kiểm tra việc của mình bị 409; sự cố ATTT có nguyên nhân gốc / bài học trong gói; báo cáo kỳ PDF ở Trung tâm báo cáo.
- [ ] Mỗi bước: test đủ, pyflakes, /simplify, security review, ui_audit 1440 + 390 sạch, tài liệu hướng dẫn.

# Task
| Bước | Task | Rủi ro | Trạng thái |
|---|---|---|---|
| ISO-1 | I1-B: evidence lazy + 12 control mới + catalog + `GET /api/evidence/overview` + test | Cao | done |
| ISO-1 | I1-F: `iso.js` Tổng quan + Biện pháp, route, Trung tâm báo cáo, hướng dẫn | TB | done |
| ISO-2 | I2: bảng `iso_document`, `iso/` + API tài liệu, Excel, Inbox / Lịch hạn, trang | Cao | done |
| ISO-3 | I3: `iso_task`, việc tự ghi, trang, xuất lịch | Cao | done |
| ISO-4 | I4: `iso_action`, sự cố ATTT, xoá dữ liệu ổ đĩa, nhật ký thao tác trong gói, báo cáo kỳ | Cao | todo |

# Hoãn (ISO)
- Ngày rà soát / người duyệt cho chính các mẫu báo cáo ICO: làm khi HSC ban hành chính thức các mẫu đó.
- Trang xem nhật ký thao tác trên web: ISO-4 chỉ đưa Excel vào gói; làm trang khi kiểm toán cần tra trực tiếp.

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
