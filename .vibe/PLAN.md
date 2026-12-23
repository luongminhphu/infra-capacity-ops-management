# PLAN — HD: Hộp đề xuất điền dữ liệu (mục 2/5 chuỗi "bớt nhập tay")
Merge: chờ chủ sản phẩm duyệt từng PR. Mục *Sau Gate 1* đè lên quyết định phía trên.

# Mục tiêu
HD — Hộp đề xuất điền dữ liệu (mục 2 / 5 của chuỗi "bớt nhập tay"). Admin mở một chỗ, thấy mọi ô của sổ thiết bị Data Center mà ICO tự suy ra được (giá trị cũ, giá trị mới, nguồn), duyệt hàng loạt, bỏ qua, hoàn tác.
# Ngoài phạm vi
- Tự ghi không cần duyệt; ghi vào OME / Zabbix / IPAM; AI; sửa ngày đưa vào dùng đang có (S09 ở Đối soát lo); thiết bị chưa có trong sổ (Liên thông → Tạo thiết bị lo).
- Đề xuất owner / hệ thống: chấp nhận = tạo hệ thống và chạy lại quy tắc, khác hẳn điền một ô → chỉ hiện số đếm + liên kết sang Cài đặt → Owner.
# Quyết định
- D1: `backend/app/dc_suggest.py::build(db, today, spend_ok)` = một nguồn số cho trang và lúc ghi, không lưu đề xuất. Mỗi dòng: thiết bị, `field`, nhãn, cũ, mới (giá trị ghi + chữ hiện), `source`, `reason`.
  Nguồn: `kind_suggestions`, `vendor_suggestions` (chỉ khi có quyền Chi phí), `zdev.proposals` cho mọi thiết bị có `attrs.zabbix` (đọc theo lô), và OME mới.
- D2: OME ghép theo `serial_key` = `hw_device_state.service_tag`, đúng một máy, số còn tươi: `model` (trống, hoặc khác khi bỏ hoa thường / dấu / tiền tố "PowerEdge"), `brand` "Dell" khi trống, `acquired_on` từ `hw_warranty.ship_date` chỉ khi trống. Dòng thành phần (`is_component`) và đã thanh lý bị loại.
- D3: hai nguồn cho cùng (thiết bị, trường) khác giá trị → hiện cả hai, đánh dấu "nguồn lệch nhau", không nằm trong chọn tất cả; giống nhau → một dòng, ghi hai nguồn.
- D4: `POST /api/assets/dc/suggestions/apply` nhận `[{id, field, expect}]` (≤ 500), dựng lại đề xuất ở máy chủ, `expect` khác → 409, không ghi dòng nào. Ghi xong một dòng `audit_log` `dc_assets.suggest_apply` có cũ / mới từng ô.
- D5: hoàn tác theo id audit đó: `POST /suggestions/undo`, chỉ trong 24 giờ, chỉ ô vẫn còn đúng giá trị đã ghi (ô đã sửa tiếp thì giữ và báo số). Không thêm bảng lô.
- D6: bỏ qua: bảng mới `dc_suggest_dismiss` (asset_id FK CASCADE, field, value, by, at; UNIQUE asset + field + value). Giá trị mới khác giá trị đã bỏ qua thì hiện lại. Có nút hiện dòng đã bỏ qua để đưa lại.
- D7: đường gán cũ (`kinds/apply-suggestions`, `vendors/apply-suggestions`, `apply-measured`) giữ nguyên API; hai nút menu ở trang Thiết bị đổi thành mở trang Đề xuất đã lọc.
- D8: tab *Đề xuất* `#/dcim/suggestions` (tab thứ 8, trần 8), chỉ admin; Inbox không thêm nguồn.
- D9: sửa `serial` phải cập nhật `serial_key` và chặn trùng SN đang dùng (như `save_manual`); `asset_key` giữ.
# Tiêu chí hoàn thành
- [ ] test số liệu cụ thể từng nguồn, xung đột hai nguồn, 409, hoàn tác khi ô đã sửa tiếp, bỏ qua rồi giá trị đổi, quyền (editor 403, tắt Chi phí thì không có NCC), số truy vấn không tăng theo số thiết bị
- [ ] toàn bộ test pass; demo có ít nhất một dòng mỗi nguồn; ui_audit 1440 + 390
# Task
HD-1 máy chủ + bảng + test (Cao) → HD-2 trang + tài liệu (TB)
# Sau Gate 1 (0 Blocker, 4 Major, 3 Minor — nhận cả; các mục này đè lên quyết định ở trên)
- C-01 → D10: nhập lại Excel, ô trống ở model / hãng / SN / ngày của dòng đã khớp giữ giá trị ICO (cùng chỗ với asset tag trong `plan()`); ghi rõ trong PR vì đổi hành vi nhập.
- C-02 → D7 sửa: xoá hai endpoint `*/apply-suggestions` + hai hộp thoại; giữ `apply-measured`, dùng chung hàm ghi của HD.
- C-03 → D6 sửa: không bảng mới; cột Text nullable `dc_assets.suggest_dismissed` (JSON `{field: value}`), khai `additive` + `stored_text`.
- C-04: trước khi ghi hiện cảnh báo bằng `bulk_warnings`; ghi đè `model` đang có, hoặc làm mất mẫu `dc_device_type` đang khớp, thì không nằm trong chọn tất cả. Một hàm ghi chung, giữ `imported_at` như `bulk_apply`.
- C-05 → D9 sửa: hàm ghi chung chặn trùng SN trên dòng chưa thanh lý; dòng khoá `sn:` không được đề xuất đổi SN đang có.
- C-06: apply gửi và so cả `old` lẫn `new`; 409 trả danh sách ô đã đổi; undo lọc đúng action, kiểm quyền Chi phí cho NCC, kiểm trùng SN, tự ghi audit; apply trả id audit.
- C-07: khử trùng theo (id, trường, giá trị), giữ nguồn đầu; ngày giao hàng chọn như `correlation/index.py` (`ship`); tách `_zabbix_devices` thành bản theo lô. OME đúng một máy và đúng một dòng sổ chưa thanh lý, SN qua `usable_serial`; mốc tươi của OME: `hw_source_state` lần đồng bộ thành công gần nhất, cùng hạn `zdev.STALE_HOURS`.
- Ngày giao hàng Dell làm ngày đưa vào dùng: theo đề xuất chủ sản phẩm đã chọn; chỉ điền ô trống, nhãn nguồn "Ngày giao hàng Dell".
- D11: `suggest_dismissed` = `{field: [giá trị…]}` (hai nguồn lệch nhau có hai giá trị), khi ghi chỉ giữ giá trị đang còn được đề xuất.

| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| HD-1 | Máy chủ + cột + test | — | Cao | review |
| HD-2 | Trang Đề xuất + tài liệu | HD-1 | TB | doing |
