# KK: biên bản kiểm kê tài sản Data Center (PDF + Excel)
Yêu cầu anh Phú 25/12/2026: biểu mẫu kiểm kê có logo, tiêu đề, khung ký ba bên ITD / ADM / FAD; bỏ cột bảo hành, Opex, đánh giá; mã biểu mẫu để trống; bỏ "SL thực tế"; Ghi chú rộng. Mẫu đã duyệt: project files `kiem-ke-dc/`.
Uỷ quyền merge: anh Phú 25/12/2026 23:53 "Khi nào đến lượt code thì thực hiện, tự merge PR vào main không cần chờ tôi duyệt" (chỉ PR này).
Ngoài phạm vi: ký điện tử, duyệt trong app, lưu / nhập lại kết quả đếm, lưu chủ sở hữu theo thiết bị.
## Quyết định
- D1 `POST /api/assets/dc/inventory-form.pdf|xlsx` {ids, filters, period, date}, quyền Xem như list.xlsx; giá trị thiết bị đọc lại từ `listing`; `ids` = danh sách đang lọc; bỏ thiết bị đã thanh lý / luân chuyển; ghi audit; có id không còn trong sổ → 409. Biên bản tự ghi "N dòng, số lượng M, trên T dòng đang dùng của sổ", N < T thì ghi *Kiểm kê một phần*, nhắc lại N và M ở khung ký. Không lưu Kho báo cáo (bản có giá trị là bản đã ký).
- D2 `report_dc_inventory.build` = một nguồn số cho PDF và Excel. Cột: STT, Mã tài sản, Thiết bị, Hãng · model, Serial, Địa điểm, Vị trí đặt, SL, Kết quả, Ghi chú.
- D3 Nhóm theo địa điểm (`siteCode`; thiếu = "Chưa rõ địa điểm", cuối), rồi tủ, U giảm dần; thành phần trong đứng ngay sau thiết bị cha, vị trí "Trong <cha> · <slot>", địa điểm theo cha; cha không nằm trong `ids` thì vẫn in dòng của con.
- D4 Không tủ → ghi chú vị trí; ghi chú trùng tên site thì để trống cho điền tay.
- D5 Logo = logo báo cáo (Cài đặt → Thương hiệu); đọc qua một helper `logo_data_url` thay 5 bản chép; chưa có logo thì hộp thoại nói rõ, bản in để trống. SVG không chèn được vào Excel.
- D6 PDF A4 ngang, `thead` lặp, khung ký `break-inside: avoid`. Trang trước khung ký (hoặc báo cáo một trang) còn trống > 15 % thì dựng lại một lần với thêm dòng kẻ ở *Kết luận và kiến nghị* (không thêm dòng trống ở bảng tài sản: chỗ chèn tay sau khi ký).
- D7 Excel: không dùng Fit to page (Excel bỏ qua ngắt trang tay khi Fit to), đặt tỉ lệ in cố định cho vừa ngang A4, ngắt trang tay trước phần cuối để khung ký không bị cắt; "Kết quả" là danh sách chọn, số Khớp / Lệch / Không thấy là COUNTIF, thêm *Chưa kiểm*.
- D8 Không ghi "đạt chuẩn ISO 27001"; chỉ "Dùng để rà soát danh mục tài sản theo ISO/IEC 27001:2022, Phụ lục A 5.9".
## Tiêu chí hoàn thành
- [ ] test: tiêu đề cột ở mọi trang có bảng, khung ký nằm trọn một trang khi 1…60 dòng, mọi trang trừ trang cuối ≥ 85 %, escape, bỏ thiết bị thanh lý, tổng SL, không có chữ bảo hành / Opex / mức; Excel mở được, cùng dòng với PDF, chống công thức.
- [ ] `test_report_center`, `test_access`, `test_api_catalog`, `test_frontend_api_usage`, `test_pdf_fill` pass; audit giao diện 1440 + 390.
## Task (Opus tự làm: ~200 dòng, mẫu PDF đã có)
T-01 backend · T-02 web + Trung tâm báo cáo + tài liệu · T-03 test. Hai commit: helper logo riêng, biên bản riêng.

---
# LK: liên kết VMware ↔ storage để chẩn đoán (app → VM → ESXi / datastore → volume → mảng)
Yêu cầu của anh Phú 25/12/2026: dữ liệu VMware và Pure / NetApp liên thông hai chiều, có hệ quả, chỉ ra điểm nghẽn để tìm nhanh nguyên nhân. Bỏ tầng SAN switch (và Xormon):
tiêu chí chọn việc là quan hệ, tác động, nguyên nhân để ra quyết định, không thành hệ thống monitoring thuần tuý.
Uỷ quyền merge: anh Phú viết trong thread này 26/12/2026 00:08 (giờ VN) "Tự duyệt PR và merge vào main mà không cần hỏi lại tôi" → LK-1 tự merge khi test, Gate 2 và security review đạt.

| Bước | Người vận hành có được | Trạng thái |
|---|---|---|
| LK-1 | Chuỗi đủ hai chiều + đoạn chậm nằm ở đâu (mảng / giữa host và mảng / hàng đợi ESXi), có số đo | done |
| LK-2 | Sơ đồ quan hệ hệ thống → VM → host / datastore → volume → mảng trên một trang, tô điểm nghẽn | — |
| LK-3 | Chiều ngược: VM nào tạo tải lên volume (IOPS, thông lượng mỗi VM), VM ồn ào, lịch sử từng volume | — |
| LK-4 | Đưa vào Sự cố / Inbox / Trợ lý sự cố: gom theo volume, mảng gốc; cảnh báo sớm | — |

LK-1 đã xong, quyết định còn hiệu lực ở HISTORY.md "LK-1". Mỗi bước sau cần Gate 1 riêng.

# Hoãn
- Đổi `VmSnapshot.datastore` sang datastore chứa nhiều dữ liệu nhất: ảnh hưởng tầng Showback và biểu đồ capacity, cần quyết định riêng.
- Độ trễ theo datastore NFS ở phía ESXi (counter `datastore.*`): LK-3 cùng số đo theo VM.
- Sổ CI nhiều datastore / nhiều volume, LUN → FlexVol: LK-4, cùng lúc sửa X04 (giao khác rỗng), chặn `_Correlator` nối hai datastore qua một VM, `_ds_storage` trả danh sách, ghi chú SLA hồi tố; để ý VM proxy backup hot-add.
