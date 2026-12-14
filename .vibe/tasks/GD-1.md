# GD-1: Zabbix item.get / trend.get → zbx_item_state (+ DEMO)
## Mục tiêu
Mỗi lượt đồng bộ Zabbix đọc thêm % dùng phân vùng HĐH và % RAM của host (item.get), mỗi ngày đọc trend 30 ngày (trend.get) và tóm
tắt thành bảng `zbx_item_state`. Chỉ đọc. Có DEMO.
## Bối cảnh cần biết
- Đọc `.vibe/PLAN.md` mục "# PLAN GD": D-GD1, D-GD2, D-GD3, D-GD4 (bắt buộc làm đúng). `.vibe/CHALLENGES.md` mục GD F1, F2, F6.
- Quy tắc CLAUDE.md: 1 (chỉ đọc — Zabbix chỉ qua `zabbix.call` + `READ_METHODS`), 2 (DEMO), 4 (schema: cột mới bảng cũ vào dict `additive` của `database.py::ensure_schema()`; bảng mới tự tạo bằng create_all), 7 (không log token), 8, 12.
- Mẫu có sẵn để bắt chước: ngân sách thời gian `hardware/ome.py::_read_power` + `config.py` `ome_power_budget_seconds`; tách lỗi phụ không làm hỏng đồng bộ chính `endpoint/collector.py::_sync_software`.
## Phạm vi
- Được sửa: `backend/app/monitoring/{zabbix.py,collector.py,demo_generator.py,models.py}`, `backend/app/config.py` (3 setting:
  `zabbix_trend_hours`=24, `zabbix_trend_budget_seconds`=120, `zabbix_trend_max_items`=20000 — env `ZABBIX_TREND_HOURS`…, theo cách các field khác khai), `backend/app/database.py` (additive), `backend/app/orphans.py` (thêm ("Số đo HĐH (Zabbix)", ZbxItemState, "source_key") vào "monitoring"), `.env.example` nếu có liệt kê biến OME tương tự, `CLAUDE.md` (quy tắc 1 đoạn Zabbix: READ_METHODS thêm `item.get`, `trend.get`, output liệt kê tường minh, không `extend`; bản đồ code dòng "Giám sát — Zabbix": thêm số đo HĐH), test mới `backend/tests/test_zabbix_metrics.py`.
- KHÔNG sửa: cmdb/, inbox.py, showback/, frontend (task khác).
## Yêu cầu chi tiết
1. `zabbix.py`: `READ_METHODS` thêm `"item.get", "trend.get"`. Hằng: ITEM_FIELDS = ["itemid","hostid","key_","lastvalue","lastclock","value_type","trends"]; TREND_FIELDS = ["itemid","clock","num","value_avg","value_max"]; TREND_BATCH = 50; TREND_DAYS = 30.
2. Hàm thuần `parse_item_key(key) -> Optional[Tuple[kind, fs, metric]]`:
   - `vfs.fs.size[<fs>,pused|total]`, `vfs.fs.dependent.size[<fs>,pused|total]` → ("fs", fs, "pused"|"total"); fs có thể trong ngoặc kép và chứa dấu phẩy (`vfs.fs.size["/mnt/a,b",pused]`), Windows `C:`; tham số thứ 2 khác pused/total → None.
   - `vm.memory.utilization` / `vm.memory.util` → ("mem", "", "pused"); `vm.memory.size[total]` → ("mem", "", "total"). Khác → None.
   - Bỏ fs bắt đầu `/boot`, `/snap/` (trả None).
3. `collect_items(cfg, version, hostids)`: item.get theo lô 500 hostid, params `{"output": ITEM_FIELDS, "hostids": lô, "monitored": True, "filter": {"status": "0", "state": "0"}, "search": {"key_": ["vfs.fs.size[", "vfs.fs.dependent.size[", "vm.memory.util", "vm.memory.size[total]"]}, "searchByAny": True, "startSearch": True}`; giữ item mà `parse_item_key` nhận. `lastclock` 0 / rỗng → không có số (value None, measured_at None).
4. Hàm thuần `summarize_trend(points, now_ts) -> dict`: points = list {clock, num, value_avg, value_max}; trả `peakPct` (max value_max), `trendDays` (số ngày UTC khác nhau có num > 0), `slopePctDay` (hồi quy tuyến tính bình phương nhỏ nhất của max theo ngày — trung bình value_max mỗi ngày? dùng max mỗi ngày — theo trục ngày, None nếu < 7 ngày), không có điểm → mọi trường None. Test có số cụ thể.
5. `collect_trends(cfg, version, itemids, budget_s, max_items, clock=time.monotonic)`: chỉ item pused; lô 50; `time_from` = now − 30 ngày; trả ({itemid: summary}, cut: bool). Hết ngân sách / quá trần / lỗi timeout đầu tiên → dừng, cut=True (lỗi khác: ném MonitoringError, kèm tên method nếu lỗi quyền, ví dụ "không có quyền gọi trend.get").
6. `models.py`: bảng `zbx_item_state` (id, source_key, hostid, itemid, kind fs|mem, fs String(255) default "", metric pused|total — hoặc gộp: một dòng / (hostid, kind, fs) với cột `used_pct`, `total_bytes`, `measured_at`, `peak_pct`, `slope_pct_day`, `trend_days`, `trend_at`). Chọn gộp: UNIQUE (source_key, hostid, kind, fs), index source_key. `zbx_source_state` thêm `metrics_at`, `trend_at`, `metrics_note` (Text) — vào additive.
7. `collector.py`: sau khi store host + commit, đọc số đo trong try/except riêng (lỗi → `metrics_note`, giữ dữ liệu cũ, sync vẫn ok). Host enabled mới đọc. Thay `zbx_item_state` theo host đã đọc xong (delete rồi insert cho các hostid có trong kết quả; host không còn trong zbx_host thì xoá). Trend: nếu `trend_at` trống hoặc cũ hơn `zabbix_trend_hours` → đọc trend; giữ peak/slope/trend_days cũ cho dòng không đọc trend lượt này (host bị cắt). `metrics_note` ghi: số host không có item khớp khoá ("N host không có item phân vùng / RAM khớp khoá chuẩn"), "cắt: còn M item chưa đọc trend" khi cut.
   Một hàm `read_metrics(cfg, hostids, want_trend)` có nhánh DEMO (`demo_generator.collect_metrics`) như `read()`.
8. DEMO `demo_generator.collect_metrics(cfg, hosts, want_trend)`: sinh item thô (đi qua `parse_item_key`) + trend giả (đi qua `summarize_trend`) cho host demo: Linux "/" + "/var", Windows "C:" + "D:" (host nhóm Windows), có đủ ca: ≥ 95 %, 90–95 %, 85–90 %, dưới 85 % nhưng dốc đầy trong ≤ 30 ngày, phân vùng lớn trống ≥ 50 GB dù 92 %, số đo cũ (lastclock 2 ngày trước), RAM: vài VM đỉnh 30 ngày thấp (20–35 %) với `vm.memory.size[total]` khớp `ramGB` của VM demo, một VM total lệch > 10 %, một VM trend < 28 ngày. Tất định (seed theo hostid).
9. Test `backend/tests/test_zabbix_metrics.py`: parse khoá (ngoặc kép + dấu phẩy, C:, /boot bị bỏ, dependent), summarize_trend có số, `call` vẫn chặn `item.create`/`history.clear`/`user.login`, collect_trends dừng khi hết ngân sách (clock giả, monkeypatch `call`), collector: lỗi số đo không làm hỏng sync host + ghi metrics_note; demo tạo được dòng zbx_item_state với ca ≥ 95 %. Xem `backend/tests/conftest.py` và test Zabbix có sẵn (`grep -l zabbix backend/tests`) để dùng fixture.
## Tiêu chí hoàn thành
- [ ] `cd backend && /home/user/venv/bin/python -m pytest tests/test_zabbix_metrics.py $(grep -l -i zabbix tests/*.py) -q` pass
- [ ] `/home/user/venv/bin/python -m pyflakes` các file đã sửa sạch
## Ghi chú / bẫy
- Python: dùng `/home/user/venv/bin/python` (venv 3.12 đã cài requirements). Không chạy cả suite (18 phút).
- Không bao giờ thêm method ngoài READ_METHODS; không dùng output "extend".
- Comment / tên biến tiếng Anh; thông báo người dùng tiếng Việt có dấu.
