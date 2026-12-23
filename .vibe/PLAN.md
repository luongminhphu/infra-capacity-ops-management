# PLAN — ND: Bộ nhân bản (mục 3 của chuỗi "bớt nhập tay")
Chuỗi (chủ sản phẩm chọn 23/12/2026): 1 NB #405 xong · 2 HD #406 xong · **3 ND đang làm** · 4 Dán là điền · 7 Kiểm kê tủ bằng điện thoại. Mỗi mục một PR, merge chờ chủ sản phẩm duyệt từng PR. Mục 5, 6 bỏ, không đề xuất lại.

# Mục tiêu
Tạo tủ rack, khoản Opex, dự án Capex, yêu cầu báo giá từ một bản có sẵn bằng form điền sẵn; tạo một lần nhiều cửa sổ bảo trì lặp hàng tuần / hàng tháng.
# Ngoài phạm vi
- Sửa cả chuỗi bảo trì, chuỗi không có ngày kết thúc; nhân bản tủ vào một ô sơ đồ; chép báo giá / hồ sơ đính kèm / tiêu chí chấm; đường API mới cho Opex / Capex / báo giá.
# Quyết định
- D1 (chung) Nhân bản = mở form tạo mới đã điền sẵn, chưa ghi gì tới khi Lưu; tên thêm " (bản sao)", ô tên được chọn sẵn; khung ghi chú nói rõ đã chép gì, không chép gì. Theo mẫu `osForm(s, {clone})`. Trong mỗi form: `editing = bản ghi && !clone`, mọi nhánh "đang sửa" (PUT, rowVersion, hoàn tác, mở lại khi 409, tiêu đề) dùng `editing`; dữ liệu vào form qua một hàm whitelist `…CloneOf()` thuần. Có ở mọi trạng thái của bản gốc.
- D2 Tủ rack: `POST /api/racks` thêm khoá `cloneFrom` (id tủ gốc). Trong một transaction: `save_rack` (gồm nhánh A / B) rồi chép `dc_rack_item` trừ `partner` theo cột (không qua `save_item`, để món nằm quá U cuối không chặn cả lần; cảnh báo do `overflow_warnings` báo). Không chép: thiết bị, thiết bị đối tác, giữ chỗ, ô sơ đồ (khu vực / hàng / cột). Giữ site. Audit `racks.create` thêm `clonedFrom` + số món. Tủ gốc không còn → 404, không ghi gì. Ghi chú của nhánh điện hiện bị form làm rơi khi sửa: form giữ lại (sửa luôn cho đường sửa).
- D3 Opex: chép loại, tiêu đề, mô tả, NCC, chu kỳ, tiền trước VAT, VAT %, cost center, owner. Không chép: ngày, năm tài chính, kỳ, tiền sau VAT (tự tính), số HĐ ngoài, PO, serial / thiết bị (chép serial làm đổi trạng thái bảo hành của thiết bị), hợp đồng, file. Trạng thái mặc định `planned`. Bản gốc có nhiều kỳ: VAT lấy của kỳ cuối như form đang làm. Ghi chú: "cùng hợp đồng, kỳ tiếp theo thì dùng Gia hạn".
- D4 Capex: chép tên, mô tả, cost center, owner, các hạng mục (loại, mô tả, NCC, số lượng, tiền, VAT, số năm, gia hạn) bỏ `id` và ngày bắt đầu. Không chép ngày go-live, năm tài chính, thiết bị. Sửa kèm lỗi có sẵn: form không mang `quantity` nên sửa dự án có số lượng > 1 bị đưa về 1; hàng hạng mục giữ `quantity`.
- D5 Yêu cầu báo giá: chép tiêu đề, loại việc, mô tả, dự toán, số báo giá tối thiểu. Không chép ngân sách gắn kèm, NCC, báo giá, điểm, kết quả.
- D6 Bảo trì lặp lại: sinh sẵn N dòng `maint_window` cùng `series_id` (String(36), nullable, khai `additive`), không tính quy tắc lúc đọc (mọi nơi đọc giữ nguyên, SLA quá khứ cố định). `POST /api/maintenance` thêm `repeat` = `weekly` | `monthly` + `until` (ngày VN, gồm cả ngày đó). Tối đa 365 ngày kể từ bây giờ và 60 lần; thời lượng phải ngắn hơn chu kỳ (7 / 28 ngày); ít nhất 2 lần. Hàng tháng tính trên lịch VN từ lần đầu bằng `add_months` (31 → ngày cuối tháng), hàng tuần +7 ngày. Kiểm hết rồi mới ghi, một commit, một audit `maintenance.create` có `seriesId` + `count`. `save_window` giữ hợp đồng hiện có vì `rollout` dùng.
- D7 Xoá chuỗi: `DELETE /api/maintenance/{id}?series=1` xoá mọi dòng cùng chuỗi có `starts_at` > bây giờ, giữ dòng đang / đã diễn ra. Xoá một dòng như cũ. Bảng: chuỗi gom về một dòng (lần kế tiếp, "còn N lần, đến dd/mm/yyyy"), mở ra thấy từng lần. Form hiện trước khi lưu: số lần và ngày cuối; phạm vi *Tất cả* + lặp lại thì hỏi xác nhận vì tắt mọi cảnh báo ở mỗi lần.
- D8 `config_backup/relink.py` chép tay danh sách cột: thêm `series_id`.
# Sau Gate 1 (0 Blocker, 5 Major, 4 Minor — nhận cả; các mục này đè lên quyết định ở trên)
- C-01 → D7: `series=1` trên dòng không thuộc chuỗi → 422, không xoá gì. Một audit `maintenance.delete` có `seriesId` + `count`. Test: cửa sổ lẻ và của rollout không bị đụng.
- C-02 → D1 sửa: KHÔNG thêm cờ `clone` vào từng nhánh. Form mở ở chế độ tạo mới: `form(null, …CloneOf(gốc), gốc)`; trong form `v = it || prefill || mặc định`, mọi nhánh `it ?` tự đi đường tạo. Playwright: lưu bản sao gọi POST, bản gốc không đổi.
- C-03 → D6: mỗi lần của chuỗi ≤ 24 giờ; lần đầu không ở quá khứ; phạm vi `all` + lặp cần `is_admin` ở máy chủ (403).
- C-04 → D2: form có ô chọn "Chép N thiết bị thụ động" (mặc định chọn, nêu các loại); body `cloneItems` true / false; trả `copiedItems`, hiện trong toast.
- C-05 → tách task như bảng dưới; sinh lại `api_client.js` một lần ở cuối (Opus).
- C-06 → D4: ô "Số lượng" thấy được ở hàng hạng mục Capex, đi qua `cpxCollect` và `cpxBodyOf`. `amountGross` hạng mục: ghi Hoãn.
- C-07: máy chủ trả `count` / `seriesId` / `copiedItems`, toast viết theo số trả về.
- C-08: `POST /api/maintenance` nhận `dryRun: true` → trả danh sách lần (không ghi); form hiện đúng danh sách đó. `add_months` dùng lại của `spend/fiscal.py`, đưa về `timeutil` nếu import chéo.
- C-09: `…CloneOf` bỏ id loại / trung tâm chi phí đã ngừng; cắt tên gốc cho vừa `maxlength` rồi mới thêm " (bản sao)" (một helper chung ở `ui.js`).
- Khoá nút Lưu khi đang gửi; trần 364 ngày; chuỗi phạm vi `ci` khôi phục thiếu CI thì thiếu lần đó, chấp nhận.
# Hoãn
- Capex: form không gửi `amountGross` hạng mục nên số nhập từ Excel lệch công thức bị tính lại khi sửa.
# Tiêu chí hoàn thành
- [ ] test tủ: chép nhánh + thiết bị thụ động, không chép đối tác / thiết bị / giữ chỗ / ô; trùng tên 422 không ghi gì; viewer 403; gốc không còn 404
- [ ] test bảo trì: tuần (số lần, giờ), tháng ngày 31 và 01:00 VN ngày 1, quá 365 ngày, thời lượng ≥ chu kỳ, dữ liệu sai không ghi gì, xoá chuỗi giữ dòng đã qua, relink giữ `series_id`
- [ ] test hàm whitelist `spCloneOf` / `cpxCloneOf` / `qtCloneOf` bằng node; POST body của bản sao lưu được qua API; quantity giữ khi sửa Capex
- [ ] toàn bộ test pass; Playwright 1440 + 390 cho 5 form; ui_audit không lệch hàng
# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| ND-1 | Tủ rack: `cloneFrom` + form (racks/service.py, routers/racks.py, racks.js, ui.js helper tên) | — | TB | doing |
| ND-2 | Bảo trì lặp lại: cột, service, router, relink, form (events/*, database.py, routers/sla.py, relink.py, sla.js) | — | Cao | doing |
| ND-3 | Form Opex, Capex (+ số lượng), báo giá (spend*.js) | ND-1 (helper tên) | TB | doing |
| ND-4 | Tài liệu, api_client, Playwright, đóng (Opus) | ND-1…3 | Thấp | todo |
