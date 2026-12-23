# CQ — /impeccable critique, vòng 3 (điểm đầu 28/40)

# Mục tiêu
Sửa các điểm bị trừ của critique trên main `39f3fb2` (hai người chấm độc lập, 28/40 và 28/40), chấm lại bằng người chấm mới, cùng đề bài, không biết điểm cũ. Chủ sản phẩm muốn ≥ 35/40; không đạt thì báo điểm thật.

# Ngoài phạm vi
- Không bảng / cột DB mới, không đổi công thức capacity, token màu, font. Không gộp Inbox với Sự cố.
- Merge: chưa có uỷ quyền, chờ chủ sản phẩm duyệt PR.

# Quyết định
- D1 `ui.js` dùng chung: `uiToast(text, {undo})` (thay `homeUndoToast`, 8 giây); ô ngày + giờ `input[data-datetime]` nâng cấp cùng cơ chế `data-date` (gõ dd/mm/yyyy HH:MM 24 giờ, ô ẩn giữ id và giá trị `YYYY-MM-DDTHH:MM` như `datetime-local` nên nơi đọc không đổi); dấu `*` ở nhãn ô bắt buộc sinh bằng CSS (`:has(:required)`), bỏ `*` gõ tay; thông báo thiếu gọi tên trường ("Nhập tên rack."); J/K/E/H/N chạy cả khi focus ở tiêu đề trang (không phải ô nhập / nút / link).
- D2 Kiểm form một kiểu: Rack, Thiết bị DC, Hệ thống, Nguồn dữ liệu, Cửa sổ bảo trì, Tra IP dùng `uiFormValid` (lỗi nằm ở ô, focus ô sai đầu tiên) như Opex. Server vẫn kiểm như cũ.
- D3 Sự cố: thêm action `unack` (đã nhận → mở) và `reopen` (đã đóng → mở lại); `POST /api/incidents/bulk/ack` (≤ 200 id, bỏ qua dòng không còn mở, trả id thật sự đã nhận; Hoàn tác chỉ các id đó). `reopen` chỉ khi sự cố còn sự kiện đang mở và không có sự cố chưa đóng khác cùng `group_key`, ngược lại 409 kèm lý do (nếu không vòng sau hệ thống đóng lại ngay, hoặc hai sự cố trùng khoá). `resolve` điền `acked_at = resolved_at` khi chưa ai nhận: `reopen` thấy hai giá trị bằng nhau thì xoá dấu nhận, về `open`; khác thì về `acked`. `reopen` chỉ trong 7 ngày từ lúc đóng và nâng `peak_level` theo sự kiện đang mở; `unack` chỉ người đã nhận hoặc admin, giữ người được giao. Mỗi thao tác một dòng audit. Toast *Hoàn tác* sau Nhận / Đóng gọi đúng hai action này.
- D4 Inbox phím E: mặc định "Chỉ đánh dấu xong"; đóng cả sự cố là nút phụ.
- D5 Thẻ VM: câu kết luận gồm mọi khối đang hiện: backup (chưa có / lỗi), agent thiếu, Sophos, phát hiện compliance, cùng các khối cũ; mức chung = nặng nhất, nêu tên khối. Mức lấy đúng từ pill của khối, không tính lại. Mọi pill đang hiện đều tính, kể cả đánh giá RPO của client và Zabbix; pill trung tính (`na`) bị bỏ.
- D6 Không kết luận khi thiếu dữ liệu: *Dùng từ 5 năm* không có ngày nào → "Chưa đủ dữ liệu"; HTTPS khi `PUBLIC_URL` trống → "Chưa khai URL ngoài"; API Backup lỗi → thẻ lỗi + Thử lại, không nói "Chưa cấu hình"; SLA: ghi số sự cố VƯỢT NGƯỠNG đang mở không thuộc hệ thống nào.
- D7 Ctrl K: rỗng → *Gần đây* (đối tượng vừa mở, `uiPref` `recentEntity`, 8 dòng, server kiểm dạng) + *Đã ghim* + thao tác; có nhãn nhóm; khung xem nhanh nói về mọi loại dòng; không thấy → gợi ý cách tìm.
- D8 Tăng tốc: phím `G` rồi một chữ đi tới trang (bảng ở `?`), ghim trang (nút trên topbar, `uiPref` `pinnedPages` ≤ 12, hiện đầu menu con và Ctrl K), nhận cả nhóm sự cố cùng lỗi.
- D9 Hướng dẫn: ô tìm + mục lục + bài theo việc ("Tôi muốn…"); link *Xem hướng dẫn* ở trạng thái rỗng / lỗi mở đúng mục.
- D10 Danh sách rỗng vì bộ lọc: nêu "0 / N" + nút *Xoá bộ lọc* (helper `uiNoMatch`).
- D11 Dọn rác: câu kết luận đầu trang, cột Lý do rộng, thẻ trên điện thoại, cách tính vào ⓘ. Thiết bị DC: Thêm · Nhập Excel · Xuất ▾ · ⋯.
- D12 Chữ: "Xuất Excel" / "Xuất PDF" một kiểu; "tủ rack" một tên; "62,3 %" có khoảng trắng; bỏ từ chuyên môn chưa dịch theo danh sách trong brief.
- D13 Lưới *Theo cluster*: ô tối thiểu đủ cho tiêu đề, tiêu đề được xuống dòng, `min-width:0`.

# Hoãn
(ghi khi đóng)

# Tiêu chí hoàn thành
- [x] Trang Capacity 1280 / 1440 / 1920 / 390: 0 pill hoặc số đè ô bên cạnh (đo bằng Playwright)
- [x] VM có backup VƯỢT NGƯỠNG thì câu kết luận thẻ VƯỢT NGƯỠNG và nêu backup
- [x] Vào trang Sự cố bằng menu rồi bấm J: dòng được chọn; gõ trong ô nhập không kích hoạt
- [x] 6 form ở D2: bấm Lưu khi trống → `aria-invalid` + focus ô đầu, không gọi API
- [x] `grep datetime-local frontend` = 0 ô nhập
- [x] Test `unack` / `reopen` / `bulk/ack`: đúng trạng thái, 409 khi hết sự kiện hoặc trùng `group_key`, vòng `record_transitions` sau đó không đóng lại, quyền như `ack`
- [x] `pytest tests -q`, pyflakes, `ui_audit.js` 1440 + 390 nền sáng: 0 lỗi mới; Gate 2, /simplify, /security-review
- [x] Chấm lại: 31 và 33, trung bình 32/40 (chưa đạt 35)

# Task (một PR)
| ID | Mô tả | File | Rủi ro | Ai | Trạng thái |
|---|---|---|---|---|---|
| T-01 | D1, D5, D7, D8, D9, D10 (helper), D13 | `ui.js`, `app.js`, `entity.js`, `routes.js`, `home.py` prefs, hướng dẫn | TB | Opus | done |
| T-02 | D3, D4 | `events/service.py`, `routers/incidents.py`, `incidents.js`, `home.js`, test | Cao | Sonnet | done |
| T-03 | D2, 7 ô ngày giờ, thanh nút Thiết bị | `racks.js`, `dc_assets.js`, `owners.js`, `sources.js`, `sla.js`, `prechange.js`, `xcheck.js` | TB | Sonnet | done |
| T-04 | D6, D10 (áp dụng), D11 Dọn rác, D12 | `showback.js`, `backup*.js`, `infra.js`, `capacity.js`, trang còn lại | TB | Sonnet | done |
| T-05 | Tài liệu, HISTORY, đo, chấm lại | | Thấp | Opus | done |
