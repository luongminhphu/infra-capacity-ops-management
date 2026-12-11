# N0b-1b: đấu nối nguồn `flex` (kind, cài đặt, lịch đồng bộ, trạng thái nguồn, form, quy tắc 1)

## Mục tiêu
Khai được nguồn Flex Appliance ở Cài đặt → Kết nối nguồn dữ liệu (hoặc biến `FLEX_i_*`), kiểm tra kết nối, đồng bộ theo lịch ở pod leader, hiện trạng thái trên thanh nguồn; DEMO chạy được. Ghi capacity Flex vào `metrics` để có xu hướng.

## Bối cảnh
- Gói `backend/app/flex/` đã có (N0b-1a, commit ea90802): `FlexConfig`, `client.collect`, `collector.sync`, `demo_generator`.
- **Làm y như nguồn Zabbix** (kind `zabbix`, gói `monitoring/`): grep `zabbix|monitoring_configs|MONITORING_KINDS|_sync_monitoring_task|ZbxSourceState` để thấy mọi điểm đấu nối. Danh sách file đã biết: `app/sources.py`, `app/config.py` (`Settings.monitoring()`), `app/collectors/scheduler.py` (`_sync_monitoring_task`, danh sách task ~dòng 475–490), `app/source_status.py` (`FAMILIES`, nhãn kind, dòng ~89), `app/orphans.py`, `app/routers/sources.py` (map kind → nhóm, test kết nối ~dòng 589), `frontend/js/views/sources.js` (`SRC_*` cấu hình form, `SRC_FIELDS`, payload). Bỏ qua `cmdb/builder.py`, `services/entities.py`, `entity.js`, `itsm/fulfil.py` (không áp dụng cho flex ở task này).
- Quyết định: CHALLENGES "Gate 1 N0b" NB-F4, F5, F7, Q3. Quy tắc CLAUDE.md 1, 2, 7 (token qua `secrets_box`, API chỉ trả `hasApiKey`), 12, 13 (nếu thêm route → `gen_api_client.py`).
- KHÔNG git stash / checkout / commit; không in biến môi trường.

## Phạm vi
- Được sửa: `backend/app/flex/*.py`, `backend/tests/test_flex.py` (mục 0), các file liệt kê ở trên + `backend/app/flex/collector.py` (chỉ để ghi metrics), `backend/app/ai_platform.py` (`_source_names`), `CLAUDE.md` (quy tắc 1 + bản đồ code), `.env.example` (nếu nguồn khác có mục mẫu ở đó), test mới `backend/tests/test_flex_wiring.py` (+ sửa test sẵn có nếu chúng liệt kê đủ KINDS / FAMILIES).
- KHÔNG sửa: `inbox.py`, `events/`, `alert_rules.py`, `monthly/`, `owners/` (task 1c); giao diện trang Flex (2a).

## Yêu cầu
0. **Sửa Gate 2 của N0b-1a trước** (CHALLENGES "Gate 2 N0b-1a", được sửa `flex/*.py` + `tests/test_flex.py`), mỗi điểm có test:
   - F1: `parse_hardware` — dòng trong `fault_doc` không khớp khoá nào của `all_doc` → thêm thành dòng riêng (mức crit / bad theo state); `all_doc` không phải dict hoặc không có khoá nào trong `appliance/rbods/ebods/jbods` → coi như không đọc được (node giữ linh kiện cũ, ghi `note`), không xoá.
   - F2: nguồn thật `/v1/nodes` cho 0 node có tên → `FlexError("Flex trả 0 node …")`, giữ dữ liệu cũ; demo không đổi.
   - F3: mọi chuỗi parser ghi vào cột String cắt theo độ dài cột thật (đọc `Column.type.length` hoặc hằng chung); test: chuỗi 300 ký tự cho mọi trường → giá trị ≤ độ dài cột.
   - F4: trong `collect`, 403 / 404 xét trước (note như cũ); `hardware_error` từ body chỉ khi status là 2xx hoặc ≥ 500; test 403 có body `errorCode` → `NO_PERMISSION_NOTE`.
   - F5: `/v3/storage` lỗi → `storage=None` + note; `store` không ghi đè `storage_json` cũ khi storage None.
   - F6: `check` từ chối tên node toàn dấu chấm hoặc chứa `..`; test `/v1/nodes/../health/hardware`.
   - A2: `_s` bỏ ký tự NUL; A3: `_ts` nhận cả mili giây (giá trị > 1e12 → chia 1000).
1. `sources.py` (A1: host Flex chỉ nhận tên máy / IP hợp lệ — dùng hàm kiểm host sẵn có của nguồn HTTPS khác; host chứa `/`, `@`, khoảng trắng → 422): kind `flex` vào `KINDS`, nhóm riêng (vd `FLEX_KINDS = ("flex",)`), dựng `FlexConfig` (host, port mặc định 443, token = apiKey giải mã, verify TLS / CA PEM như nguồn HTTPS khác), `flex_configs(settings)`; biến môi trường `FLEX_i_HOST`, `FLEX_i_TOKEN`, `FLEX_i_PORT`, `FLEX_i_NAME`, `FLEX_i_DEMO`, `FLEX_i_VERIFY_SSL` theo mẫu biến của nguồn khác. `Settings.flex()` ở `config.py`.
2. Test kết nối (`routers/sources.py`): gọi `GET /v1/nodes` qua `FlexClient` → "Kết nối tốt — Flex <version> · N node." (version lấy từ node đầu); lỗi → thông điệp không chứa token.
3. `scheduler`: `_sync_flex_task(cfg)` dưới khoá theo nguồn, đưa vào danh sách task cùng nhóm Zabbix; ghi `job_runs` như các nhóm khác (theo mẫu `run_syncs`).
4. `source_status.py`: họ `backup` (Flex là phần cứng của Backup) nhãn kind "Flex Appliance"; ok / error / stale / never theo `flex_source_state`. `orphans.py`: nhóm flex với 3 bảng.
5. `ai_platform._source_names`: thêm `FlexNode.name`, hostname + name của instance trong `flex_source_state.instances_json` (parse JSON, an toàn khi lỗi).
6. `collector.sync` (sau store thành công): `metrics.record(db, "flex", [(<source_key>, "capacity", c), (key, "allocated", a), (key, "available", av)])` — chỉ khi số không None; kiểm `metrics` có giới hạn / danh sách kind hợp lệ không (đọc `metrics.py`), nếu có thì đăng ký `flex`.
7. `sources.js`: mục `flex: { port: 443, title: 'Flex Appliance (Veritas)', label: 'Flex Appliance', keyLabel: 'Personal API token (tài khoản chỉ đọc)', hostHint: 'flex-console.corp.local' }`, `SRC_FIELDS.flex = ['key']`, payload gửi apiKey. Nhãn tiếng Việt, một dòng (quy tắc 6).
8. `CLAUDE.md` quy tắc 1: thêm câu "Flex Appliance chỉ GET qua `flex/client.py::check` (whitelist `/v1/nodes`, `/v1/nodes/{n}`, `/v1/nodes/{n}/health/hardware` (`include=all`), `/v3/storage` (`include=enclosures`), `/v3/instances`; header `X-Auth-Token` = personal API token dán sẵn, không gọi `/v1/login`, `/v1/tokens*`, `health/services?live=`, không chạy lệnh `support …`)". Bảng bản đồ code: một dòng "Flex Appliance (N0b)" mô tả gói `flex/`.

## Tiêu chí hoàn thành
- [ ] `test_flex_wiring.py`: tạo nguồn flex demo qua API admin → đồng bộ (`POST /api/admin/sources/{id}/sync` hoặc gọi task) → `flex_node` có 1 dòng, `/api/sources/status` có kind flex mức ok; GET nguồn trả `hasApiKey` true và không chứa token; test kết nối demo trả "Kết nối tốt"; metrics kind `flex` có 3 điểm.
- [ ] `python -m pyflakes` sạch trên file sửa; `python backend/scripts/gen_api_client.py` không đổi gì (hoặc đã chạy nếu có route mới).
- [ ] `cd backend && python -m pytest tests -q --deselect "tests/test_pdf_fill.py::test_every_pdf_page_is_full[backup-pdf]"` pass.
