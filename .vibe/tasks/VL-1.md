# VL-1: Backend — xếp hạng VM trong Ctrl K, IP phụ, dữ liệu xem trước; vm_card thêm hạ tầng + agent
## Mục tiêu
`GET /api/search` tìm VM theo mọi IP (kể cả IP phụ), xếp VM khớp đúng lên đầu, mang dữ liệu xem trước; `GET /api/entities/vm` trả thêm `ips`, `infra`, `agents` cho khối "Hồ sơ nhanh VM".
## Bối cảnh cần biết
- PLAN.md mục "PLAN VL" (D1–D9) + CHALLENGES.md "VL Gate 1" (C-01…C-08) — đọc trước.
- Quy tắc CLAUDE.md: 1 (chỉ đọc DB, không gọi nguồn), 7 (auth giữ nguyên), 8 / 12 (không N+1, dùng helper sẵn có), 9 (VM kèm IP), 11 (test số cụ thể).
- KHÔNG thêm route, KHÔNG đổi `sub` của hit (Hỏi ICO chuyển `label` + `sub` sang AI — `ask_ico.py:114`). Không đổi schema.
## Phạm vi
- Được sửa: `backend/app/services/entities.py`, `backend/tests/test_entities.py` (hoặc file test mới `backend/tests/test_vm_lookup.py`).
- Được đọc / gọi (không sửa): `correlation/models.NetIface`, `config.noise_networks` (tên thật: xem `correlation/rules.py:313`), `shared/identity` (`norm_ip`, `is_noise_ip`, `short_name`), `std_agents/compliance` (`agent_sources`, `matrix`, `AGENTS`), `cmdb/query`, `hardware/service.card_block` qua `_ome_block`.
- KHÔNG sửa: frontend, router, model, mọi file khác.
## Yêu cầu chi tiết
1. Map IP phụ: hàm `_vm_ips(db)` cache bằng `_cached("vm_ips", CACHE_SECONDS, …)` → `{(source_key, owner_ref): [ip,…]}` từ `NetIface` lọc `source_kind == "vcenter"`, `owner_kind == "vm"`, `ip` khác NULL; bỏ IP `is_noise_ip(ip, noise_networks())`; giữ thứ tự ổn định (sắp theo ip). Khoá VM = `(v["vcenterKey"], v.get("instanceUuid") or v["vm"])`. Danh sách IP của VM = IP chính `ipAddress` (nếu hợp lệ, không nhiễu) đứng đầu + các IP còn lại không trùng. Hàm `_ips_of(v, ipmap)` dùng chung cho search và vm_card.
2. Search VM (thay vòng lặp VM trong `search`): với mỗi VM tính hạng (nhỏ = tốt):
   0 = khớp đúng IP chính; 1 = khớp đúng tên VM / IP phụ / guestHostname / `short_name(guestHostname)` (so lower-case);
   2 = tên / hostname / bất kỳ IP bắt đầu bằng t; 3 = chứa t ở bất kỳ trường nào; không khớp = bỏ.
   Sắp theo (hạng, VM tắt sau VM bật, tên lower), rồi cắt PER_TYPE. Hit giữ nguyên `type` / `label` / `sub` / `entity` hiện có, thêm:
   `"matched": "ip" | "ip2" | "name" | "hostname"`, `"matchedValue": <giá trị đã khớp>` (ưu tiên trường của hạng tốt nhất; ip chính → "ip", IP phụ → "ip2"),
   `"vm": {"ips": ips[:4], "ipMore": max(0, len(ips) - 4), "guestHostname", "isPoweredOn", "cluster", "host", "vcpu", "ramGB", "diskProvGB", "os": guestFullName or toolsGuestFullName}`.
   Không truy vấn thêm DB mỗi VM (chỉ map cache).
3. Thứ tự: nếu `norm_ip(term)` hợp lệ và không VM nào có hạng 0 hoặc 1 → dòng `type == "ip"` (do `_xcheck_hits` tạo, ở đâu đó trong `out`) chuyển lên đầu danh sách `items`. Không thêm dòng ip mới.
4. vm_card thêm:
   - `"ips"`: danh sách đầy đủ (≤ 16) theo mục 1.
   - `"infra"`: `{"server": …, "datastore": …}`.
     `server`: lấy dòng host của VM trong `hosts` (`_find(hosts, "host", v["host"], v["vcenterKey"])` hoặc cách sẵn có), `_server_ref(db, host.get("serial"))` → nếu có thì thêm `model` (`ci attrs` model hoặc từ `_ome_block`), và từ `_ome_block(db, serial, user, features)` chỉ lấy `level`, `levelText`, `name`, `idracUrl`; không có serial / CI → None.
     `datastore`: datastore CI qua link `stored_on` của CI VM (`CiLink.from_ci == ci.id, relation == "stored_on"`, CI active), lấy cái đầu (theo tên) → `{"id", "name", "primary": True, "count": số link stored_on}` + phần storage. Tách đoạn tìm volume / mảng (`backed_by` → `on`) trong `datastore_card` thành helper `_ds_storage(db, ds_ci) -> Optional[dict]` trả đúng dict `storage` hiện có, `datastore_card` gọi helper đó (hành vi thẻ datastore giữ nguyên). Gắn vào `datastore["storage"]`. Không có CI VM / không link → None.
   - `"agents"`: chỉ khi `ci` có: `sources = compliance.agent_sources(db, now)`, `cols` = mã agent có `configured`; không cột nào → None. Ngược lại `rows = list(compliance.matrix(db, {ci.id}, now, sources, cols))`; có dòng → `{"cols": [{"code","label"} cho cols], "cells": {code: cell của cols}}`; không dòng (VM tắt / template / ngoài 2 giờ) → `{"cols": …, "cells": None, "note": "Không áp dụng (VM tắt hoặc template)"}`. `now = utcnow()` (models).
5. Test (số liệu cụ thể, chạy với SQLite như `test_entities.py`, monkeypatch `get_latest_combined`): thêm NetIface rows thủ công.
   - VM A ipAddress "10.1.2.3", VM B ipAddress "10.1.2.30"; gõ "10.1.2.3" → A đứng đầu `matched == "ip"`; B vẫn có (hạng 2).
   - VM C có IP phụ "172.16.5.9" trong net_iface (source_key = vcenterKey, owner_ref = instanceUuid) → gõ "172.16.5.9" → C đầu, `matched == "ip2"`, `vm.ips` = [IP chính, "172.16.5.9"].
   - Hai VM, VM D IP chính "10.9.9.9", clone E có "10.9.9.9" chỉ là IP phụ → D đứng trên E.
   - guestHostname "app01.corp.local" → gõ "app01" → `matched == "hostname"` hạng 1.
   - IP phụ "172.17.0.1" (nhiễu docker mặc định) không vào `vm.ips`.
   - IP đầy đủ "10.200.0.1" không VM nào → items[0]["type"] == "ip".
   - `q=10.1.2` với dữ liệu test cũ vẫn chỉ ra ["vm"] (test cũ giữ pass); `sub` của hit VM không đổi.
   - vm_card: `ips` đúng thứ tự; `infra` None khi chưa có CI; với CI VM + datastore CI + link stored_on (+ volume backed_by, array on) → `infra.datastore.storage.volume` đúng; `agents` None khi không nguồn agent.
## Tiêu chí hoàn thành (phải chạy được)
- [ ] `cd backend && python -m pytest tests/test_entities.py tests/test_vm_lookup.py tests/test_report_center.py tests/test_ask_ico*.py -q` pass (dùng venv `/home/user/venv/bin/python`).
- [ ] `python -m pyflakes app/services/entities.py <file test>` sạch.
## Ghi chú / bẫy đã biết
- `_latest` trả list mới mỗi 30 s; không giữ tham chiếu.
- `_find` có thể rơi sang VM cùng tên ở vCenter khác — không đổi hành vi đó.
- Tên trường camelCase. Comment tiếng Anh. Không in ra secret.
