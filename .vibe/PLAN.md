# UX — Sửa theo /impeccable critique 23/12/2026 (25/40)

# Mục tiêu
Kỹ sư trực thấy việc cần làm ngay ở màn hình đầu, câu kết luận mỗi trang nói đúng và ngắn, biểu đồ đúng tỷ lệ, mọi ô nhập có tên. Báo cáo đầy đủ: thư viện project `critique/2026-12-23-giao-dien-ico.md`.

# Ngoài phạm vi
- Không route, bảng mới; số liệu giữ nguyên. Backend chỉ đổi câu lý do + khoá sự cố của disk pool (D3) và thêm `sig` ở danh sách sự cố (D7).
- Không đổi token màu, font; không gộp hai danh sách Inbox / Sự cố.

# Quyết định
- D1 Trang chủ: *Làm trước* chuyển vào cột chính ngay dưới câu kết luận, 3 cột ngang từ 1024 px (tham số `mainExtra` của `uiVerdictBand`); cột phải còn dòng tồn đọng + một dòng capacity (mức, số việc nghẽn, link) thay đoạn overcommit. Ô *Mọi mức* lên cùng hàng tab.
- D2 Điều hành: câu chính "Capacity <mức>, nhưng <n cluster / hệ thống> và <mảng> <MỨC>" ≤ ~90 ký tự; dưới câu là tên đối tượng (kèm vCenter) và mảng kèm số sự kiện; điểm trừ chỉ ở bảng Điểm sức khoẻ. Luật tính mức (`execScoreVerdict.lv`) không đổi.
- D3 `storage_level`: ngày đếm là tới mức high-water, không phải tới đầy: ≤ 0 ngày → "đã chạm ngưỡng high-water", còn lại "chạm ngưỡng high-water sau N ngày". Mức, ngưỡng không đổi. Khoá sự cố của pool ổn định theo tên pool (Gate 1 F1).
- D4 Tổng quan DC: ô *Dùng từ 5 năm* dùng chung hàm mức với trang Thiết bị (`dcAgedStatus`); câu kết luận = điểm nặng nhất trong danh sách, phần còn lại là ý phụ.
- D5 Tủ: thứ tự tên + mức → lỗi vị trí / phần cứng → 4 số chính → bản vẽ + bảng → nhánh điện → 3 số phụ → giữ chỗ; Sửa / Thiết bị thụ động / Bỏ khỏi ô / Xoá vào `uiMoreMenu`. Ô U ghi thêm "N lỗi vị trí" cạnh pill 4 mức khi mức do lỗi.
- D6 Thẻ đối tượng: bỏ tiền tố "Kéo xuống:". Capacity: câu kết luận nêu số VM / host nghẽn lấy từ báo cáo nghẽn đã tải sẵn.
- D7 Sự cố: trong một mức, các dòng cùng nguồn + trạng thái + người được giao + `sig` (`assist.signature`), không chập chờn, từ 3 dòng trở lên: hiện dòng đầu + nút "Xem thêm N đối tượng cùng lỗi" (kiểu "Xem thêm" của Inbox). Dòng đang chọn nằm trong nhóm thì nhóm mở. Số đếm và file Excel không đổi. Trợ lý: không có nguyên nhân thì một câu, cách tính vào ⓘ; nguyên nhân cùng sự cố và trùng tiêu đề sự cố bị bỏ (đã có ở Diễn biến). *Giao việc*, *Số phiếu* vào menu khi sự cố chưa đóng.
- D8 Chẩn đoán backup: chiều cao cột = % của vùng cột riêng (không tính nhãn); khối *Chẩn đoán* lên trước bản đồ nhiệt.
- D9 ⓘ trong `<label>`: `uiTipUpgrade` gán `for` của nhãn vào ô nhập + `aria-label` = chữ nhãn. Các ô lọc thiếu nhãn: `aria-label`.
- D10 `.table-scroll{position:relative}` để `.sr-only` trong bảng không đẩy trang trượt ngang. Chỉ cột sắp xếp được mới có con trỏ tay.
- D11 Ctrl K rỗng: thao tác của miền đang mở đứng trước; thêm thao tác vận hành (Chẩn đoán lỗi backup, Kiểm tra trước thay đổi, Khai cửa sổ bảo trì, Tra IP).
- D12 Dọn rác: thiếu đơn giá thì ô số nói số đề xuất, không nói "0 đ"; ẩn loại không có đề xuất; bảng đề xuất lên trước *Theo hệ thống* và *Quét datastore*.
- D13 Lỗi nhỏ: gợi ý tiền nằm trong dòng trợ giúp; menu điện thoại cuộn tới mục đang mở; lề nút Phạm vi; bảng quy tắc cảnh báo hiện đủ 19 dòng + nút mở Kênh thông báo; hàng cluster ở Kiểm kê phần cứng mở bằng bàn phím; tương phản nút Xoá khi rê (tối); công tắc bật dùng màu nhấn, không dùng màu AN TOÀN; bậc tiêu đề; focus sau lỗi tạo tài khoản; chữ 10–11 px ngoài rail.
- D14 `ui_audit.js` chờ trang nạp xong thay vì 2 giây cố định (lần này đo sót trang Liên thông).

# Hoãn
- Ô `datetime-local` (5 chỗ) hiện theo ngôn ngữ trình duyệt: cần ô ngày + giờ riêng, chạm 4 form đang chạy đúng → làm khi có người nhập nhầm.
- Nhận xử lý hàng loạt ở trang Sự cố: Inbox đã có thao tác hàng loạt trên việc gộp.
- Focus ban đầu của hộp thoại form vào ô đầu; bảng Agent tiêu chuẩn lặp một lý do khi chưa ghép; KPI 12 tháng chưa có giá trị tháng này; gom nút trang Thiết bị.

# Tiêu chí hoàn thành
- [x] Trang chủ: đỉnh dòng việc đầu ≤ 600 px ở 1440 × 900, ≤ 740 px ở 390 × 844
- [x] `dcim/linkage` không trượt ngang ở 390 / 768 / 1024 / 1280; cột 19 lỗi cao hơn cột 13 lỗi đúng tỷ lệ
- [x] 0 ô nhập thiếu tên trên mọi tab + hộp thoại Opex / Capex; `#planTarget.labels.length` = 1
- [x] `ui_audit.js` 96 trang × 1440 / 390: 0 cuộn ngang, 0 lệch hàng, 0 chữ bị cắt, 0 lỗi JS; sáng + tối
- [x] `pytest tests -q`, pyflakes; Gate 2, /simplify, /security-review

# Task (một PR; Opus tự làm: nhiều sửa nhỏ, nối chéo cùng vài file dùng chung)
| ID | Mô tả | Rủi ro | Trạng thái |
|---|---|---|---|
| T-01 | Dùng chung: D9, D10, D13, D14 | TB | done |
| T-02 | Kết luận: D1, D2, D3, D4, D6 | TB | done |
| T-03 | Sự cố D7, tủ D5, backup D8, Ctrl K D11, Dọn rác D12 | TB | done |
| T-04 | Ảnh trước / sau, tài liệu, HISTORY gọn < 200 dòng | Thấp | done |
