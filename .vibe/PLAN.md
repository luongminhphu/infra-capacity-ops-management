> **Uỷ quyền chủ SP 21/12 00:00 (thẻ quyết định):** DX-13, DX-4, DX-5, DX-9, DX-6 tự merge. Bước RK dưới đây **chưa** có uỷ quyền merge: PR chờ chủ SP duyệt.

# PLAN ZX — Thông số switch / firewall từ Zabbix vào DCIM (21/12, chủ SP 20/12)
Bản nháp + khảo sát + Gate 1 (BLOCK → đã sửa): `/mnt/project-files/zabbix-xormon/plan-draft.md`, `challenges-draft.md`. Xormon bỏ (bản free không có Public API). Không có uỷ quyền merge: PR chờ chủ SP.
## Mục tiêu
Thiết bị mạng (switch, firewall) trong sổ DCIM hiện **thông số đo được** từ Zabbix (model, serial từng thành viên stack, firmware, PSU / quạt / nhiệt 4 mức, cổng tổng / up / theo tốc độ, lần đọc); serial đo chưa có trong sổ lên Đối soát (S01), ghép theo tên mà serial khác sổ → S16; admin cập nhật serial / model của sổ từ số đo bằng nút có xem trước.
## Ngoài phạm vi
Xormon; SAN switch / storage qua Zabbix (HSC chưa giám sát); bảng từng cổng; Inbox / cảnh báo từ mức thiết bị (Zabbix tự cảnh báo); S04 / S05 cho Zabbix; lưu firmware vào sổ; mặt tủ (DX-14 phần trạng thái) — hoãn.
## Quyết định
- D1 Chỉ `item.get` (đã có trong `READ_METHODS`) + `selectValueMap`; output liệt kê tường minh; không đổi quy tắc 1.
- D2 Host thiết bị = host thuộc nhóm trong `deviceGroups` của nguồn (CSV, ô trên form nguồn — Zabbix không khai qua biến môi trường); trống = không đọc. Lấy nhóm từ `zbx_host.groups_json` vừa đồng bộ, không gọi thêm `host.get`.
- D3 Bảng `zbx_device` (UNIQUE source_key + hostid): vendor, model, firmware, `serials_json` [{serial, member}], `level`, `components_json` [{kind psu|fan|temp|cluster, member, name, level, text}], `ports_json` {total, up, down, bySpeed}, `unknown_n`, `measured_at`. Thay theo nguồn trong transaction; đọc lỗi giữ dữ liệu cũ, ghi `zbx_source_state.devices_at` / `devices_note` (2 cột additive nullable).
- D4 Parser thuần `monitoring/devices.py` theo key (không theo tên template): `system.hw.serialnumber[entPhysicalSerialNum.N]` → thành viên (số trong tên "Switch N:"), `system.hw.model` / `model` / `applianceModel`, `system.sw.os` / `watchguard.system.firmware` / `firewallVersion`, `sensor.(psu|fan|temp).status[…]`, `cluster.*`, `net.if.status|oper.status|speed|type[…]` (chỉ số `[ifX.N]` hoặc `[N]`). Item `state=1` (không hỗ trợ) bỏ.
- D5 Mức theo **chữ valuemap** so token exact (normal/ok/nominal/up/available → ok; warning/below-min/above-max → warn; critical/faulty/notFunctioning/shutdown/down → crit cho sensor; notPresent/absent → bỏ); chữ lạ / không valuemap → không rõ, đếm `unknown_n`. Mức thiết bị = xấu nhất của sensor; cổng down không làm xấu mức.
- D6 Cổng vật lý: `ifType` 6 / 117 / 161 khi có; không có thì theo tiền tố tên (Gi, Te, Twe, Tw, Fo, Hu, Fa, eth, Po), bỏ Vl / VLAN- / Lo / Nu / Ap.
- D7 Ghép một nơi: `devices.match(assets, devices)` thuần, gọi trong `cmdb/builder._dc_assets`; serial (mọi serial của thiết bị, `usable_serial`) > tên ngắn (`short_name` của `zbx_host.host` / `system.name` ↔ `short_name(device_id)`, so không phân biệt hoa thường, `_`/`-` giữ nguyên) duy nhất trong nhóm `network`; ghi attrs CI dc_asset `zabbix` [{source, hostid, member, matchedBy}].
- D8 Đối soát: `serial_rows` thêm `zbx_device` (family `monitoring`); `RUNNING` thêm `zbx_device`; `SOURCE_NAMES` có `monitoring`; S01 bỏ serial của thiết bị đã ghép theo tên; S16 mới "Serial thiết bị khác sổ" (ghép theo tên, sổ có serial, không serial đo nào trùng). S04 / S05 giữ tuple cũ.
- D9 Cập nhật sổ: `GET /api/assets/dc/{id}/profile` thêm khối `measured`; `POST /api/assets/dc/{id}/apply-measured` (`require_admin`) nhận **tên trường** (serial, model, brand), server tự lấy giá trị từ `zbx_device` (không tin body); chỉ khi đúng một thiết bị ghép; serial chỉ khi thiết bị một thành viên hoặc thành viên đã xác định; audit như sửa tay; giữ `asset_key`.
## Tiêu chí hoàn thành
- [ ] `pytest tests/test_zabbix_devices.py` (fixture thật đã che: c9300 stack 2 serial + PSU, c9500 chữ up/down, watchguard, sophos), ghép / S01 / S16, apply-measured (admin, không tin body, asset_key giữ).
- [ ] Zabbix vẫn đúng 4 method; output item liệt kê tường minh.
- [ ] DEMO: switch `demo-sw-core` hiện model / 2 thành viên / PSU lỗi; S01 cho thành viên thứ hai; nút cập nhật xem trước + áp dụng.
- [ ] `python -m pytest tests -q`, pyflakes, `gen_api_client.py`, `/simplify`, `/security-review`, ui_audit 1440 + 390.
## Task
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| ZX-1 | Đọc thiết bị Zabbix: config `deviceGroups`, `devices.py`, `collect_devices`, bảng, collector, demo, form nguồn, orphans / config_backup | Cao | done |
| ZX-1b | Sửa theo Gate 2 ZX-1 (C-11…C-16) | Cao | done |
| ZX-2 | Ghép + CMDB + Đối soát S01 / S16 | Cao | done |
| ZX-3 | API khối `measured` + apply-measured + giao diện khung chi tiết | Cao | done |
| ZX-4 | Tài liệu, CLAUDE.md bản đồ code, HISTORY | Thấp | done |
## Hoãn
- SAN switch / storage qua Zabbix khi HSC thêm template (Brocade FC / Cisco MDS). Trạng thái thiết bị mạng lên mặt tủ (DX-14). Inbox / cảnh báo từ mức thiết bị.
