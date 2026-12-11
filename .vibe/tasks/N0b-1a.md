# N0b-1a: gói `flex` — client chỉ đọc, parser, models, collector, demo + test

## Mục tiêu
Đọc phần cứng + capacity của Veritas Flex Appliance (≥ 5.0) chỉ bằng GET, lưu trạng thái theo node, có chế độ DEMO. Chưa đấu nối nguồn / scheduler / UI (đó là 1b, 1c).

## Bối cảnh
- Spike API: `.vibe/ref/flex-api-spike.md` §1 (endpoint, trường). Chưa có JSON thật → parser khoan dung, fixture dựng từ schema.
- Quyết định: PLAN.md mục "Kế hoạch N0b", CHALLENGES.md "Gate 1 N0b" NB-F2, F4, F7, F8 (bắt buộc đọc).
- Quy tắc CLAUDE.md: 1 (chỉ đọc), 2 (demo), 4 (schema additive — bảng mới qua `create_all` là được), 7 (không log token), 12.
- Mẫu tham khảo: `backend/app/monitoring/` (Zabbix: `__init__` config + error, client `JsonClient(..., proxy=False)`, collector thay theo nguồn giữ `first_seen`, demo), `backend/app/hardware/` (OME, quy đổi mức). `storage/http.JsonClient`. `shared/stored_text.json_column`.
- Skill: `vmware-collector` (mẫu collector / demo) nếu cần.
- KHÔNG chạy git stash / checkout / commit; không in biến môi trường.

## Phạm vi
- Được tạo: `backend/app/flex/__init__.py` (`FlexConfig` dataclass: key, name, host, port=443, token, verify_tls, demo; `FlexError`), `flex/client.py`, `flex/parse.py`, `flex/models.py`, `flex/collector.py`, `flex/demo_generator.py`, `backend/tests/fixtures/flex_*.json`, `backend/tests/test_flex.py`.
- Được sửa: `backend/app/models.py` hoặc nơi import model của gói để `create_all` thấy bảng (làm như `monitoring/models.py` đang được đăng ký — tìm cách repo làm), đăng ký `stored_text` cho `props_json`.
- KHÔNG sửa: sources.py, scheduler, routers, frontend, inbox, CLAUDE.md (task 1b / 1c).

## Yêu cầu
1. **client.py** — `FlexClient(cfg)`: `JsonClient(cfg, f"https://{host}:{port}/api", product="Flex Appliance", api_hint="Flex Appliance REST", allow=<từ chối mọi phương thức ≠ GET>, proxy=False)`; header `X-Auth-Token: <token>` cho mọi request. Hàm `get(path, params)` kiểm **trước khi gửi**: path `fullmatch` một trong `^/v1/nodes$`, `^/v1/nodes/(?P<n>[A-Za-z0-9._-]+)$`, `^/v1/nodes/(?P<n>[A-Za-z0-9._-]+)/health/hardware$`, `^/v3/storage$`, `^/v3/instances$`; params whitelist theo path: hardware chỉ `{}` hoặc `{"include": "all"}`, storage chỉ `{}` hoặc `{"include": "enclosures"}`, còn lại `{}`. Sai → `FlexError` (không gửi). Tên node từ response được quote khi ghép path. Không log token. `token_expires_at(token)`: decode phần payload JWT base64url (không kiểm chữ ký) lấy `exp` → datetime UTC; không phải JWT / lỗi → None.
   `collect(cfg)` trả dict: `nodes` (từ `/v1/nodes`), mỗi node: `faults` = `GET hardware` không params, `hardware` = `GET hardware?include=all`; 404 ở hardware → `hardware=None, faults=None, note="Flex < 5.0 …"`; 403 ở hardware → `hardware=None` + `note` thiếu quyền (nodes / storage vẫn dùng); lỗi khác của một node → `error` riêng node đó, node khác vẫn đọc; `storage` = `/v3/storage?include=enclosures`; `instances` = `/v3/instances` (lỗi → [] + note); `tokenExpiresAt`. 401 / lỗi `/v1/nodes` → `FlexError` (cả nguồn lỗi).
2. **parse.py** (thuần):
   - `parse_node(item)`: `name`, `serial` (`serial-number`), `state`, `version`, `firmware`, `bios`, `ipmiIp` (đầu tiên), khoan dung khi thiếu.
   - `parse_hardware(all_doc, fault_doc)`: duyệt `appliance[]`, `rbods[]`, `ebods[]`, `jbods[]` → mỗi enclosure (`kind`, `id`, `shelfId`) → `types[].type` → `components[]` → dòng `{enclosureKind, enclosureId, shelfId, type, id, state, status, level, props}`. Mức (NB-F2): khoá `(enclosureKind, enclosureId, type, id)` có trong `fault_doc` → `crit` nếu `state` (không phân biệt hoa thường) ∈ {failed, critical, offline, error}, ngược lại `bad`; không có trong tập lỗi → `ok`. `fault_doc is None` (không đọc được) → mức `None` (= chưa biết). `props`: các cặp khoá–giá trị trong `properties` ngoài State / Status, giá trị đổi về chuỗi, tối đa 32 cặp, khoá / giá trị cắt 255. Trả kèm `lastCached` / `lastResponded` (UNIX → datetime UTC, None nếu thiếu).
   - `parse_storage(doc)`: `capacity`, `reserved`, `allocated`, `available` (bytes, int hoặc None), `enclosures[]` (`id`, `capacity`, `internal`, `primary`).
   - `parse_instance(item)`: `id`, `name`, `hostname`, `application` (`application-name`), `version` (`display-version`), `nodes` (tập `state[].node`), `states` (message ngắn).
3. **models.py**: `flex_source_state` (source_key PK, last_ok_at, last_error, last_error_at, token_expires_at, note, storage_json Text JSON, instances_json Text JSON), `flex_node` (id PK, source_key, name, serial, state, version, firmware, bios, ipmi_ip, last_cached, last_responded, polled_at, error, note; UNIQUE source_key+name), `flex_component` (id PK, source_key, node, enclosure_kind, enclosure_id, shelf_id, type, comp_id, state, status, level, state_since, props_json; index source_key+node). Đăng ký JSON cho các cột Text JSON qua `stored_text`.
4. **collector.py**: `read(cfg)` (demo → demo_generator, thật → client.collect), `store(db, cfg, data, now)`: một transaction; cập nhật source state; **thay theo node** (NB-F4): node có trong `nodes` → upsert dòng node; node đọc lỗi → giữ linh kiện cũ, ghi `error`; node đọc được → thay linh kiện của node đó, `state_since` giữ từ dòng cũ khi `(enclosureKind, enclosureId, type, compId)` và `level` không đổi, ngược lại = now; node biến khỏi `/v1/nodes` → xoá node + linh kiện. `sync(db, cfg)` theo mẫu Zabbix (lỗi nguồn → ghi lỗi, giữ dữ liệu cũ, không raise ra ngoài nếu mẫu Zabbix không raise). Log chỉ tên loại exception, không log token / response.
5. **demo_generator.py**: 1 node `flex-demo-n1` (Flex 6.0, serial giả), appliance 5360: loại Fan (6), Power (2 — `Power Supply 2` Failed), Disk (12 — `Disk 7` Degraded… nằm trong tập lỗi), Network (4), Temperature (3); 1 shelf `rbods` 1 với Disk 24 ổ OK; `last-cached` = now − 5 phút; storage capacity 1 PB tổng / 620 TB đã cấp phát; instances: NetBackupPrimary hostname `nbu.demo`, NetBackupMedia hostname = một media server có trong `backup/demo_generator` (tìm tên thật trong file đó), MSDP. Token giả không phải JWT → `tokenExpiresAt=None`. Demo trả cùng dạng dict với `collect`.

## Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests/test_flex.py -q` pass, gồm test:
  - whitelist: từ chối `/v1/login`, `/v1/tokens/metrics`, `/v1/nodes/a%2Fb`, node `a/b`, `?live=1`, `include=foo`, phương thức POST/PUT/DELETE — không có request nào gửi đi (mock `JsonClient.request` hoặc urlopen);
  - header `X-Auth-Token` có mặt; `proxy=False`;
  - `token_expires_at`: JWT có `exp=1767225600` → 2026-01-01 00:00 UTC; chuỗi không phải JWT → None;
  - parse fixture `flex_hardware_all.json` + `flex_hardware_faults.json`: đếm đúng số linh kiện (nêu số cụ thể), PSU Failed → crit, Disk Degraded → bad, linh kiện ngoài tập lỗi State lạ ("Optimal") → ok; thiếu `properties` không lỗi; props cắt 32 cặp;
  - collect: 404 hardware → `hardware=None` + note, 403 → note thiếu quyền + nodes vẫn có; lỗi một node không ảnh hưởng node khác;
  - store: `state_since` giữ khi mức không đổi qua 2 lần store, đổi khi mức đổi; node lỗi giữ linh kiện cũ; node biến mất bị xoá; demo store chạy được.
- [ ] `python -m pyflakes` sạch trên file mới.
- [ ] `python -m pytest tests -q -x --deselect "tests/test_pdf_fill.py::test_every_pdf_page_is_full[backup-pdf]"` pass (bảng mới không vỡ test schema / config_backup registry — nếu registry test yêu cầu khai bảng mới thì thêm 3 bảng vào EXCLUDED của `config_backup/registry.py`, được phép sửa file đó).

## Bẫy
- `JsonClient.request` nối params vào URL — kiểm whitelist trước khi gọi.
- Đừng dùng `include=all` làm nguồn mức trạng thái (NB-F2).
- Không đặt tên gói trùng thư viện chuẩn (`flex` ổn).
