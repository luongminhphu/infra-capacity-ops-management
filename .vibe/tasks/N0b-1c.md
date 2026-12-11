# N0b-1c: Inbox nguồn `flex` + sự kiện / sự cố / báo cáo tháng / hồ sơ / quy tắc cảnh báo

## Mục tiêu
Lỗi phần cứng / dữ liệu phần cứng cũ / dung lượng cấp phát vượt của Flex Appliance hiện ở Trang chủ (Inbox), đi vào kho sự kiện / sự cố như nguồn `hardware` (OME), có quy tắc cảnh báo riêng.

## Bối cảnh
- Gói `backend/app/flex/` + nguồn `flex` đã đấu nối (commit 45f3d09). Bảng: `FlexSourceState` (storage_json, instances_json, token_expires_at, note, last_ok_at, last_error), `FlexNode` (name, serial, version, last_cached, last_responded, polled_at, error, note, hw_error_code, hw_error_message, hw_last_failed), `FlexComponent` (node, enclosure_kind, enclosure_id, type, comp_id, state, status, level, state_since, props_json).
- Quyết định: CHALLENGES "Gate 1 N0b" NB-F3 (một mục Inbox / node, alertKey theo node như OME), NB-F4 (dữ liệu cũ > 2 giờ → THEO DÕI), NB-F6, A4 (token hạn = mục quản trị, không thành sự cố).
- Dữ liệu thật đã biết: production trả lỗi `V-476-0-30002` (kẹt thu thập phần cứng từ 29/04/2026); `/v3/storage` `allocated` > `capacity`, `available` âm (−517 GB, 100,6 %).
- Mẫu: `inbox.hardware_items` (dòng ~731) — làm y kiểu đó. `inbox.credential_items` cho hạn key.
- Quy tắc CLAUDE.md 5 (tiếng Việt có dấu, ngắn, nêu vấn đề → việc cần làm), 7, 11, 12. KHÔNG git stash / checkout / commit; không in biến môi trường.

## Phạm vi
- Được sửa: `backend/app/inbox.py` (`SOURCE_LABELS`, hàm `flex_items`, `PROVIDERS`), `backend/app/events/service.py` (`SOURCES`, `SOURCE_FEATURE`), `backend/app/monthly/service.py` (`ITEM_SOURCES`), `backend/app/owners/profile.py` (`FACETS`), `backend/app/alert_rules.py` (`_RULES`), `backend/app/flex/collector.py` (chỉ mục 5), test mới `backend/tests/test_flex_inbox.py`, test sẵn có nếu chúng liệt kê đủ nguồn (vd test so khớp `SOURCES` / `SOURCE_LABELS` / số nguồn Cài đặt → Cảnh báo).
- KHÔNG sửa: trang Flex (2a), `backup/diagnose.py` (2c), client / parse.

## Yêu cầu
1. `SOURCE_LABELS["flex"] = "Flex Appliance"` đặt ngay sau `"backup"`; `PROVIDERS` thêm `("flex", flex_items, False)`; mục có `feature="backup"`.
2. `flex_items(db)` (chỉ nguồn flex đang bật trong `get_settings().flex()`, không có → `[]`), mỗi **node** tối đa một mục mức tệ nhất, `alert_key=_key("flex", source_key, node)`, `key` kèm mức (như OME):
   - linh kiện `level` crit / bad → mức đó; tiêu đề `Flex <node>: linh kiện hỏng` / `… cảnh báo`; mô tả liệt kê `<type> <comp_id>: <state>` (tối đa ~8, cắt 500 ký tự); `events` = mỗi linh kiện lỗi một dòng (`_event(level, f"{type} {comp_id}", state + " · từ " + to_vn_str(state_since))`).
   - node có `hw_error_code` → mức `bad`: "Flex <node>: không đọc được sức khoẻ phần cứng" — mô tả "Flex báo <mã> từ <hw_last_failed dd/mm/yyyy>; trong thời gian này lỗi quạt / nguồn / ổ đĩa không được báo. Liên hệ đội vận hành Flex hoặc hãng." (KHÔNG nhắc lệnh `support …`). Nếu `hw_last_failed` > 7 ngày trước → `crit`.
   - node `error` (đọc lỗi) → `warn` "Flex <node>: lần đọc gần nhất lỗi".
   - dữ liệu cũ (NB-F4): `last_cached` có giá trị và cũ hơn 2 giờ so với `polled_at` (hoặc now) → `warn` "dữ liệu phần cứng cũ từ …" (chỉ khi không có mức tệ hơn; nếu có, thêm câu vào mô tả).
   - Gộp: mức = tệ nhất trong các lý do của node; mô tả nối các lý do.
   - `facts`: phiên bản Flex, serial, IPMI, lần đọc (`last_cached` giờ VN). `page="bk-appliance"`, `query=f"s={quote(src)}&n={quote(node)}"`, `page_label="Xem appliance"` (trang làm ở 2a — route có thể chưa tồn tại, giữ chuỗi này).
3. Mục **dung lượng** mỗi nguồn (từ `storage_json`): `allocated / capacity ≥ 100 %` hoặc `available < 0` → `crit` "Flex <tên nguồn>: đã cấp phát vượt dung lượng vật lý" (mô tả: cấp phát X TB / tổng Y TB (Z %), còn trống −W GB; không tạo / nới được instance, volume); ≥ 90 % → `bad`; ≥ 80 % → `warn`. Số kiểu vi-VN qua helper sẵn có (`vn_g` / `_num`). `alert_key=_key("flexcap", source_key)`.
4. `events/service.py`: `"flex"` vào `SOURCES`, `SOURCE_FEATURE["flex"] = "backup"`. `monthly.ITEM_SOURCES` thêm `"flex"`. `owners/profile.FACETS["flex"] = "Flex Appliance"` (nếu FACETS phải đủ mọi SOURCES). `alert_rules._RULES["flex"] = (" (phần cứng, dung lượng)", True, "bad")`.
5. Hạn token (A4): trong `flex/collector.sync`, khi `tokenExpiresAt` có giá trị và nguồn là dòng `DataSource` (kind flex, key) có `credential_expires` trống → ghi `credential_expires = tokenExpiresAt.date()` để `credential_items` sẵn có nhắc trước 14 ngày (mục quản trị, không thành sự cố). Không ghi đè giá trị admin đã nhập.

## Tiêu chí hoàn thành
- [ ] `test_flex_inbox.py` với số liệu cụ thể:
  - demo sync → có mục `flex` mức `crit` cho `flex-demo-n1` (PSU 2 Failed), events gồm PSU 2 và Disk 7; một alertKey / node;
  - node có `hw_error_code="V-476-0-30002"`, `hw_last_failed` = now − 226 ngày → mục `crit`, mô tả chứa "V-476-0-30002" và không chứa "support";
  - storage capacity 82 003 982 381 219 / allocated 82 521 411 645 939 / available −517 429 264 720 → mục `crit`, mô tả chứa "100,6 %";
  - storage 85 % → `warn`; 70 % → không có mục;
  - `last_cached` cũ 3 giờ, không lỗi khác → `warn`;
  - `events.service` ghi được sự kiện nguồn `flex` (gọi `record_transitions` / `_ops_alerts` như test hardware sẵn có làm);
  - tắt feature backup → sự cố flex bị ẩn (`_hidden_sources`);
  - JWT có `exp` → `DataSource.credential_expires` được điền; đã có giá trị thì giữ.
- [ ] `python -m pyflakes` sạch trên file sửa.
- [ ] `cd backend && python -m pytest tests -q --deselect "tests/test_pdf_fill.py::test_every_pdf_page_is_full[backup-pdf]"` pass.
