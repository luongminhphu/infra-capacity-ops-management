# RP: Loại "Nguồn" và "Diskshelf" cho thiết bị thụ động (bản nháp, khảo sát trên main e93ff6a)

## Mục tiêu
Ở form *Thêm thiết bị thụ động* khai được (1) thanh nguồn ngang, (2) diskshelf có công suất tiêu thụ, số đó cộng vào điện của tủ.

## Quyết định (mặc định, chủ sản phẩm đổi được)
- D1: mã `pdu`, nhãn "Nguồn", mặt mặc định *Sau*, 1 U; hành xử như Patch Panel (0 W, không serial).
- D2: PDU đang khai ở Thiết bị Data Center giữ nguyên; form nhắc không khai cả hai nơi.
- D3: mã `disk_shelf`, nhãn "Diskshelf", mặt mặc định *Cả thân*. Chỉ loại này hiện thêm ba ô: *Công suất (W)* bắt buộc, *Nhánh* (Chưa khai / A / B / A+B) và *Khối lượng (kg)* không bắt buộc.
- D4: cột mới `dc_rack_item.power_w` INTEGER, `feed` VARCHAR(2), `weight_kg` INTEGER, nullable, thêm vào `additive` của `ensure_schema()`; cùng miền giá trị với `dc_assets.power_w` / `feed`.
- D5: diskshelf dùng lại `calc.device_power` (nguồn số "Khai tay"), vào tổng W, BTU, nhánh A/B, điện còn dùng được, Tìm chỗ đặt máy. API từ chối khi thiếu W; dòng cũ lỡ thiếu W hiện "Chưa có", không coi là 0 W.
  Nhánh để trống tính như A+B và vào "n thiết bị chưa khai nhánh", như thiết bị thường.
- D6: các loại thụ động khác vẫn 0 W; `POWERED_KINDS` chặn ở đường ĐỌC (`report` + `calc`), không chỉ khi ghi. Đổi sang loại khác thì giữ W trong DB nhưng không tính, nên tab cũ / pod cũ không làm mất hay cộng nhầm số.
- D7: hình trên sơ đồ dùng lại mặt "Lưu trữ" (`draw = "storage"`), không vẽ mặt mới. "Nguồn" có mặt mới `pdu-1`.
- D8: diskshelf cần serial / bảo hành / tuổi thì khai ở Thiết bị Data Center (đã có công suất khai tay), không khai cả hai nơi: sẽ cộng đôi điện. Form nhắc.
- D9: kg của diskshelf vào tải sàn; trống kg thì tính là "thiếu kg". Thụ động khác không tính kg như hiện nay.

## Mục đã khai "FLEX DISKSHELF-01"
Ảnh cho thấy đó là thiết bị thụ động loại *Khác* (dòng phụ "Khác" = nhãn loại; thiết bị thường hiện model). Chuyển: bấm mục đó → đổi *Loại* sang Diskshelf → nhập W, nhánh → Lưu.
PUT cập nhật cùng bản ghi, giữ U / mặt / nhãn / ghi chú, không sinh dòng mới. Không tự chuyển hàng loạt theo tên (đoán nhãn không an toàn).

## Ngoài phạm vi
Số ổ cắm, công suất / nhánh cấp của "Nguồn"; serial, đọc công suất tự động; chuyển dữ liệu tự động.

## Chỗ sửa
- `racks/models.py`, `database.py` (cột); `racks/text.py` (`KIND_TEXT`, `DEFAULT_FACE`, `POWERED_KINDS`); `racks/calc.py` (công suất + tập vào nhánh và kg = thiết bị thường + `POWERED_KINDS`); `racks/service.py` (`save_item`, `report`, `seed_demo`); `racks/draw.py` (hiện W cho loại có điện); `routers/racks.py` (audit ghi W, nhánh).
- `frontend/js/views/racks.js`: `RK_KIND`, `RK_DEFAULT_FACE`, `RK_PLATE1`, form ẩn / hiện ô, W trên sơ đồ.
- `scripts/gen_device_sprite.py` + `devices.svg` (mặt `pdu-1`); `docs/huong-dan-chi-tiet.md`.
- PDF / Excel tủ đọc cùng dict nên có số sẵn; sửa chữ ngầm hiểu thụ động = 0 W ở `excel_racks.py:29`, `report_racks.py:100`, `report_rack_elevation.py:65`; màu ở `excel_dc_catalog.py:122`.
- Sao lưu cấu hình: cột mới tự theo bảng `dc_rack_item`; kiểm khôi phục file cũ thiếu cột.

## Tiêu chí
- calc: tủ có diskshelf 450 W nhánh A + máy 300 W A+B → totalW 750, nhánh A 750, B 300; dòng `patch_panel` có `power_w=450` trong DB → 0 W; `feedUnknown` không đếm patch panel; `singleFeed`, `freeW`, `fit`, `missingWeight` có số cụ thể.
- API: tạo / đổi loại `other` → `disk_shelf` giữ id; đổi ngược → 0 W; PUT chỉ `label` giữ W, nhánh, kg; W trống / âm / chữ → 422; nhánh sai → 422; viewer 403.
- `KIND_TEXT` / `DEFAULT_FACE` khớp `RK_KIND` / `RK_DEFAULT_FACE`; `ensure_schema` thêm cột trên bảng cũ; khôi phục file sao lưu cũ.
- `pytest tests -q` đạt; `ui_audit.js` 1440 + 390 px; ảnh form, sơ đồ, PDF.

## Quy trình
Gate 1 bắt buộc (schema, số liệu điện). Một PR, một task Opus tự làm. Bắt đầu từ main sau khi PR giao diện merge (đang sửa `racks.js`).

## Gate 1 (fable-critic, 23/12): PASS WITH CONCERNS, 0 Blocker
- F1 Major W lọt vào loại không có điện → nhận (D6). F2 Major tải sàn báo thiếu → nhận (D9). F3 Major tách tập trong calc + test → nhận (Tiêu chí).
- F4 PUT thiếu khoá → nhận. F5 hai pod lệch số tạm thời khi rollout → chấp nhận, ghi vào PR. F6 bảng loại ở Danh mục không gồm thụ động → ghi tài liệu. F7 chữ / màu → nhận; giữ nhãn "Nguồn" vì chủ sản phẩm chọn.
- Q1 chỉ Diskshelf có W, thêm loại khác = thêm mã vào `POWERED_KINDS`. Q2 "Nguồn" là yêu cầu gốc của thread, giữ. Q3 W bắt buộc.

## Bổ sung: thiết bị 4U (yêu cầu 23/12 16:52)
- Hiện trạng: chiều cao U là ô nhập số, 4U đã nhận ở mọi nơi (Đặt thiết bị / Mẫu thiết bị / Giữ chỗ / nhập Excel 0–20 U, thiết bị thụ động 0–10 U). Không có danh sách chọn để thêm.
- Thiếu: hình. Sprite chỉ có mặt 1U / 2U nên máy 4U bị vẽ thành hai máy 2U chồng nhau (`draw.tiles`, `racks.js::rkArt`). Số liệu U, chồng U và ô gộp Excel vẫn đúng.
- D10: thêm mặt 4U `server-4`, `storage-4` (dùng cả cho Diskshelf), `network-4`, và mặt sau `rear-4` / `rear_net-4`; các loại khác vẫn ghép 2U. Hai hàm xếp mặt dùng cùng luật: 4 → 2 → 1, chỉ lấy mặt có trong sprite.
- Tiêu chí: `tiles("server", 4)` = một mặt 4U, `tiles("server", 5)` = 4 + 1, loại không có mặt 4U = 2 + 2; web và PDF khớp nhau; thêm span 4 vào test sẵn có; thử diskshelf thụ động 4U; Excel gộp đúng 4 dòng; ảnh trước / sau.
- Sửa MASTER (dòng *Hình thiết bị / tủ rack*: mặt máy 1U / 2U / 4U).
