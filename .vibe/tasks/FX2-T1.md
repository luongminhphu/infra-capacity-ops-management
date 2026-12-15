# FX2-T1: backend — dịch vụ NetBackup trên media server Flex + dịch vụ appliance Flex
## Mục tiêu
Đồng bộ NBU đọc trạng thái dịch vụ NetBackup của các media server / primary chạy trên Flex; đồng bộ Flex đọc `health/services`;
lý do mới vào `flex.service.node_reasons` (trang Flex, Inbox, PDF, Excel dùng chung).
## Bối cảnh cần biết
- Quyết định: D-FX2-1…5 trong `.vibe/PLAN.md` mục "PLAN FX-2". Chủ SP đã BỎ `/v1/tasks`: KHÔNG thêm route đó.
- Quy tắc CLAUDE.md: 1 (chỉ đọc — thêm ngoại lệ vào quy tắc 1 trong task này), 2 (DEMO), 4 (schema), 7 (không log body / bí mật), 11, 12.
- Skill: `netbackup-api`.
- Fixture mẫu thật (đã thay tên): `backend/tests/fixtures/nbu_host_services_media.json` (18 dịch vụ, 7 RUNNING gồm cả 5 thiết yếu),
  `nbu_host_services_status21.json` (body lỗi `{"errorCode":21,"errorMessage":"socket open failed",…}` — HTTP 500),
  `nbu_config_hosts.json` (dạng `{"hosts":[{uuid, hostName, nbuHostType,…}]}`, có 1 uuid xấu `../../config/policies` phải bị bỏ),
  `flex_health_services.json`, `flex_health_hardware_30002.json`.
## Phạm vi
- Được sửa: `backend/app/backup/client.py`, `backup/collector.py`, `backup/demo_generator.py`, `backend/app/models.py` (bảng mới cuối phần backup + đăng ký `json_column` ở cuối file như các cột JSON khác),
  `backend/app/flex/client.py`, `flex/parse.py`, `flex/collector.py`, `flex/models.py`, `flex/demo_generator.py`, `flex/service.py`,
  `backend/app/inbox.py` (chỉ chỗ gọi `node_reasons`), `backend/app/database.py` (dict `additive`), `backend/app/collectors/retention.py` nếu cần, `CLAUDE.md` (quy tắc 1 + dòng Flex trong bản đồ code), test mới `backend/tests/test_flex_services.py`.
- KHÔNG sửa: frontend, report_flex.py, excel_flex.py, flex/analyze.py, mọi client nguồn khác.
## Yêu cầu chi tiết
1. **NBU client** (`backup/client.py`): hàm module `collect_host_services(cfg, hosts: Dict[str, Optional[str]]) -> Dict[str, Dict]`
   (khoá = tên ngắn `short_name`, giá trị uuid đã biết hoặc None). Một phiên riêng: `login()` … `finally: logout()` như `collect_dr`.
   - Nếu có host thiếu uuid: `GET /config/hosts` một lần; ghép `short_name(hostName)` → `uuid`, chỉ nhận uuid khớp
     `^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$` (uuid đã lưu cũng kiểm lại).
   - Mỗi host có uuid: `GET /admin/hosts/{uuid}/services` → parser thuần `parse_host_services(doc)` → list `{name (id), status (upper), startUp}`
     (cắt chuỗi ≤ 64). Lỗi `NetBackupError` của một host → `{"error": str(exc)[:300]}`, không dừng các host khác.
   - Tối đa `MAX_SERVICE_HOSTS = 10` host / lượt. Trả `{host: {"uuid", "services" (list | None), "error" (str | None)}}`; host không tìm được uuid → error "Không thấy host trong /config/hosts".
   - Không log body; log chỉ tên kiểu exception.
2. **Bảng** `nbu_host_service` (model `NbuHostService` trong `models.py`): `id`, `nbu_key` String(64) not null, `host` String(255) not null, `uuid` String(36),
   `read_at`, `last_ok_at` DateTime, `error` Text, `services_json` Text (list, đăng ký `json_column`), `bad_streak` Integer not null default 0;
   UNIQUE (`nbu_key`, `host`). Bảng mới → `create_all` tạo, không cần `additive`.
3. **Collector NBU** (`backup/collector.py`): `_sync_host_services(db, cfg, now)` gọi sau bước try-log trong `_sync_netbackup_locked`, bọc
   `try/except Exception` (log tên kiểu, `db.rollback()`), như bước try-log.
   - Host cần đọc = `flex.service.nbu_service_hosts(db, cfg.key)` (import trong hàm): tên ngắn hostname của instance `MEDIA_APPS`
     trong mọi nguồn Flex có `_nbu_cfg(...)` là nguồn NBU này. Rỗng → không gọi mạng; xoá dòng `nbu_host_service` của host không còn trong tập.
   - Demo (`cfg.demo`): payload thô từ `demo_generator.host_services_payload(cfg, hosts)` qua CÙNG parser; demo: primary đủ 5 thiết yếu RUNNING,
     media `nbrmms` STOPPED (để thấy đếm lượt), không có host lỗi.
   - Lưu: đọc được → `last_ok_at = read_at = now`, `error=None`, `services_json`; lỗi → `read_at = now`, `error`, giữ `services_json` cũ.
     `problem` = (đọc được và có dịch vụ thiết yếu STOPPED) hoặc (lỗi và `last_ok_at` không None). `bad_streak = bad_streak + 1 if problem else 0`.
4. **Luật thuần** ở `flex/service.py`: `ESSENTIAL_NBU = ("bpcd", "vmd", "nbrmms", "nbsl", "nbsvcmon")`,
   `nbu_service_state(row, now) -> {host, level ("ok"|"bad"|"crit"|None), stopped: [...], text, readAt, lastOkAt, error}`:
   - `read_at` None hoặc cũ > 24 giờ → level None, text "chưa đọc / dữ liệu cũ".
   - đọc được, thiết yếu STOPPED: streak ≥ 2 → "crit", streak 1 → None (text ghi "lần đọc đầu, chờ lượt sau").
   - lỗi + `last_ok_at` có: streak ≥ 2 → "bad" (text "Primary không nối được <host> từ <to_vn_str(last_ok_at)>"); chưa từng ok → None (text "chưa đọc được: <error>").
   - còn lại "ok".
   - `node_reasons(n, comps, now, nbu=None)`: thêm tham số `nbu` = list kết quả `nbu_service_state` của host chạy trên node (`_media_hosts`);
     mỗi host level bad / crit → một lý do `kind "nbuService"`, `ref` = host, title "Dịch vụ NetBackup dừng trên <host>: …" hoặc "Không đọc được dịch vụ NetBackup trên <host>", `since` = `last_ok_at` (lỗi) / None.
   - Helper một lần cho nhiều node: `nbu_states_by_node(db, sources) -> {(source_key, node): [state…]}` (1 truy vấn `nbu_host_service`, dùng instances của `FlexSourceState`); `_source` và `inbox.flex_items` gọi một lần rồi truyền vào `node_reasons`. Không N+1.
   - `_actions` kind `nbuService`: crit → "Đội NetBackup kiểm tra và khởi động lại dịch vụ <list> trên <host>; xem log nbsvcmon." ;
     bad → "Kiểm tra instance <host> còn chạy trên Flex Console và mạng / firewall từ primary tới host (cổng 1556)." (ICO không chạy lệnh nào).
   - `_node_out` thêm `nbuServices` (list state của node) và `applianceServices` (xem 5).
5. **Flex `health/services`**: thêm vào `flex/client._ROUTES` đường `/v1/nodes/{n}/health/services` chỉ với params `{}` (giữ chặn `live=`; test).
   Trong `collect`, mỗi node gọi trong try riêng (FlexError → `node["services"] = None`); parser thuần `parse_services(doc)` ở `parse.py` →
   `{"enabled": bool|None, "lastChecked": datetime|None, "services": [{name (service-name), state (int|None), description ≤ 200}]}` (đọc cả `local-svc`, `cluster-svc`, `instances` nếu là list).
   Lưu `flex_node.services_json` (Text, nullable, `additive` + `json_column` dict); None = giữ giá trị cũ. Demo: `autosupport-client` state 2 giống mẫu.
6. **CLAUDE.md quy tắc 1**: câu Flex thêm `/v1/nodes/{n}/health/services` (không tham số, cấm `live=`) vào whitelist; thêm câu NBU:
   "dịch vụ NetBackup (FX-2) chỉ GET `/config/hosts` và `/admin/hosts/{uuid}/services` (`backup/client.py::collect_host_services`, uuid kiểm regex), không start / stop dịch vụ, không gọi `/v1/tasks` của Flex (trả mật khẩu NBU không che)". Dòng *Flex Appliance (N0b)* của bản đồ code thêm một cụm ngắn về FX-2.
## Tiêu chí hoàn thành (phải chạy được) — python: `/tmp/venv312/bin/python` (tạo bằng `python3.12 -m venv /tmp/venv312 && /tmp/venv312/bin/pip install -r backend/requirements.txt pytest httpx moto pyflakes` nếu chưa có)
- [ ] `cd backend && /tmp/venv312/bin/python -m pytest tests/test_flex_services.py tests/test_flex_service.py tests/test_flex_analyze.py tests/test_flex_report.py tests/test_backup_collector*.py tests/test_inbox*.py -q` pass (tên file test có sẵn: kiểm bằng `ls backend/tests | grep -i "flex\|backup_coll\|inbox"`).
- [ ] Test mới với số liệu cụ thể: parser media mẫu thật → 18 dịch vụ, `nbu_service_state` = ok; bỏ `nbrmms` (STOPPED) streak 1 → None, streak 2 → crit, stopped == ["nbrmms"];
  lỗi status 21 chưa từng ok → None; đã ok rồi lỗi 2 lượt → bad; read_at 25 giờ trước → None; uuid xấu trong `nbu_config_hosts.json` bị bỏ (client giả lập bằng monkeypatch `NetBackupClient.get`, không mạng);
  `check("/v1/nodes/x/health/services", {"live": "true"})` ném FlexError; `parse_services` mẫu thật; mẫu `flex_health_hardware_30002.json` → `hardware_error` + `node_reasons` cho lý do hwError "crit" khi now = 15/12/2026.
- [ ] Đồng bộ demo NBU + Flex (`sync_netbackup` demo hai lượt) → dòng `nbu_host_service` cho host demo, media `bad_streak == 2` và lý do `nbuService` crit trên node demo.
- [ ] `/tmp/venv312/bin/python -m pyflakes` các file .py đã sửa sạch.
- [ ] Báo cáo: diff tóm tắt + output lệnh thật.
## Ghi chú / bẫy đã biết
- Test dùng `sync_vcenter` / dữ liệu dùng chung có thể làm test khác fail theo thứ tự: tự dọn bảng mới trong test.
- `NetBackupError` của lời gọi HTTP 500 đã có `_error_detail` (errorMessage + errorCode) — không thêm body thô.
- Không đổi hành vi FX-1; `node_reasons` cũ gọi không có `nbu` vẫn chạy.
