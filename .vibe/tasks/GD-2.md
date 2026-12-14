# GD-2: Ổ đĩa HĐH theo VM — dịch vụ + Inbox `guestdisk` + thẻ VM
## Mục tiêu
Từ `zbx_item_state` (GD-1, đã xong) suy ra phân vùng HĐH của mỗi VM với mức 4 cấp; Inbox nguồn mới `guestdisk` "Ổ đĩa trong HĐH";
khối Zabbix trên thẻ VM hiện phân vùng + RAM. Cung cấp helper dùng chung cho GD-3 (RAM thừa).
## Bối cảnh
- `.vibe/PLAN.md` "# PLAN GD": D-GD4, D-GD5 (làm đúng), D-GD6 (chỉ để biết GD-3 cần gì). CHALLENGES GD F2, F4.
- Quy tắc CLAUDE.md 5, 7 (escape), 8 (không N+1), 9 (VM kèm IP — Inbox `_attach_vm_ip` tự gắn cho event có entity vm), 12.
- Code có sẵn: `monitoring/models.py::ZbxItemState`, `monitoring/service.py::vm_block`, `cmdb/builder.py::_zabbix` (CI VM `attrs.zabbix` = {monitored, hosts:[{source, hostid}], matchedBy, confidence}), `cmdb/query.py` (`parse_attrs`, `attrs_of`), `inbox.py::datastore_items` / `contention_items` (mẫu item + `_entity_link` + `ci=`), `services/entities.py:442`, `frontend/js/views/entity.js::zbxVmHtml`, `shared/levels.py`.
## Phạm vi
- Được sửa: `backend/app/monitoring/service.py`, `backend/app/inbox.py`, `backend/app/events/service.py` (SOURCES + nhãn nếu có SOURCE_NAMES riêng), `backend/app/alert_rules.py` (`"guestdisk": ("", False, "bad")`), `backend/app/ops_alerts.py` (`_KEY_PREFIX_SOURCE` "gd"), `backend/app/owners/profile.py` FACETS, `backend/app/mcp_infra.py` INCIDENT_SOURCES, `frontend/js/views/entity.js` (+ CSS cuối `frontend/css/modules.css` nếu cần), test mới `backend/tests/test_guest_disk.py`. Nếu test có danh sách nguồn tĩnh (vd `tests/test_frontend_markup.py`) cần thêm thì thêm.
- KHÔNG sửa: monitoring/zabbix.py, collector.py, showback/, capacity.py, core.js.
## Yêu cầu
1. `monitoring/service.py`:
   - Hằng: `STALE_HOURS = 24`, `FREE_SKIP_GB = 50`, `FULL_DAYS = 30`.
   - Hàm thuần `fs_level(used_pct, total_bytes, slope_pct_day, trend_days, measured_at, now) -> (level|None, days_to_full|None, stale)`:
     số đo cũ > STALE_HOURS hoặc None → (None, None, True/False); days_to_full = (100 − used)/slope khi trend_days ≥ 7 và slope > 0;
     ≥ 95 crit, ≥ 90 bad, ≥ 85 warn, ngoài ra days_to_full ≤ 30 → warn, còn lại ok; nếu total_bytes biết và trống ≥ 50 GB và
     không có dự báo đầy ≤ 30 ngày → ok (bỏ qua).
   - `vm_metrics(db, now=None) -> Dict[(vcenterKey, vmName), dict]`: một truy vấn CI VM có attrs chứa zabbix (lọc SQL kiểu LIKE trên cột attrs — xem tên cột trong `cmdb/models.py`), một truy vấn `ZbxItemState` theo các (source, hostid) cần (một query, `tuple_` IN hoặc lọc source_key IN rồi so trong Python). Mỗi VM: `disks` [{fs, usedPct, totalGB, freeGB, daysToFull, level, stale, measuredAt ISO}] (gộp mọi host khớp, sắp theo mức), `memory` {usedPct, peakPct, totalGB, trendDays} chỉ khi đúng MỘT host và confidence "high" (dành GD-3; ngoài ra None), `level` = worst các disk có level, `ciId`, `vcenterKey`, `vm`. Khoá VM: xem CI VM lưu vcenter / tên ở đâu (attrs hoặc cột) — đọc `cmdb/builder.py` phần dựng CI VM.
   - `vm_block` thêm `disks` và `memory` (cho VM đó; dùng cùng hàm thuần, không dựng toàn bộ danh sách: chỉ đọc ZbxItemState của các host trong `z`).
2. `inbox.py`: `SOURCE_LABELS["guestdisk"] = "Ổ đĩa trong HĐH"` (đặt sau "datastore"), `guestdisk_items(db)`: một mục / VM khi có phân vùng mức bad/crit HOẶC có daysToFull ≤ 30; level = worst; key `_key("gd", vc, vm, level)`, `alert_key=_key("gd", vc, vm)`, title "VM <vm>: ổ <fs> dùng 96,1 %" (phân vùng xấu nhất, + " · đầy sau ~N ngày" nếu có), detail liệt kê phân vùng, `ci={"type": "vm", ...}` theo cách các nguồn khác gắn CI VM (xem `contention_items` / `_entity_link("vm", …)`), facts, events = mỗi phân vùng một event có entity vm. Thêm vào PROVIDERS sau datastore.
3. Đăng ký nguồn ở events.SOURCES, alert_rules (mặc định TẮT, min "bad"), ops_alerts prefix "gd", owners/profile FACETS, mcp_infra INCIDENT_SOURCES. Grep `"contention"` toàn backend + frontend để chắc không sót chỗ liệt kê nguồn có sự kiện (healthscore, monthly: KHÔNG thêm).
4. `entity.js::zbxVmHtml`: thêm bảng nhỏ phân vùng (Phân vùng · Đã dùng · Dung lượng · Đầy sau · Mức) dùng `uiLevelPill`, `fmtNum`/helper số vi-VN có sẵn, `esc()` cho tên phân vùng; số đo cũ ghi `uiTag('số đo cũ')`; dòng RAM "RAM dùng X % · đỉnh 30 ngày Y %" khi có. Không có dữ liệu → không hiện bảng. Không `/api/` trực tiếp.
5. Test `backend/tests/test_guest_disk.py`: `fs_level` có số (95, 90.5, 86, 70 + slope 1,5 ⇒ 20 ngày ⇒ warn, 92 % của 2 TB ⇒ ok, số đo 2 ngày ⇒ stale), `guestdisk_items` với CI + ZbxItemState dựng tay (mục chỉ bad+/dự báo, không có mục cho warn tĩnh), `vm_metrics` memory None khi confidence medium hoặc 2 host, alert_rules có guestdisk tắt mặc định. Dùng fixture DB của `backend/tests/conftest.py`.
## Tiêu chí hoàn thành
- [ ] `cd backend && /home/user/venv/bin/python -m pytest tests/test_guest_disk.py tests/test_zabbix_metrics.py $(grep -l -E "inbox|alert_rules|ops_alerts|INCIDENT_SOURCES|FACETS" tests/*.py | tr '\n' ' ') -q` pass
- [ ] pyflakes các file .py đã sửa sạch
- [ ] `node --check frontend/js/views/entity.js`
## Bẫy
- Python `/home/user/venv/bin/python`. Không chạy cả suite.
- Hook Impeccable có thể báo sau khi sửa file giao diện: lỗi thật thì sửa.
- UI tiếng Việt có dấu; số kiểu vi-VN.
