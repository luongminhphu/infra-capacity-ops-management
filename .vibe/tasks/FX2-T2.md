# FX2-T2: sửa các finding Gate 2 của FX-2 (đã commit 46961fc)
## Mục tiêu
Trạng thái dịch vụ NetBackup không bị báo sai (AN TOÀN giả, CẢNH BÁO giả do lỗi đọc của ICO) và không bị xoá oan.
## Bối cảnh
- PLAN FX-2 (`.vibe/PLAN.md`), brief cũ `.vibe/tasks/FX2-T1.md`, quyết định Gate 2 ở `.vibe/CHALLENGES.md` mục "FX-2 Gate 2".
- Quy tắc 1, 2, 4, 7, 12 của CLAUDE.md. Skill `netbackup-api`.
## Phạm vi
- Được sửa: `backend/app/backup/client.py`, `backup/collector.py`, `backup/demo_generator.py`, `backend/app/flex/client.py`, `flex/collector.py`, `flex/service.py`, `backend/app/orphans.py`, `backend/tests/test_flex_services.py`, `docs/huong-dan-chi-tiet.md` (đoạn "Dịch vụ NetBackup").
- KHÔNG sửa: schema (không cột / bảng mới), frontend, CLAUDE.md, analyze.py.
## Yêu cầu chi tiết
1. **F1** `flex/client.collect`: `/v3/instances` lỗi → `instances = None` (ghi chú giữ nguyên). `flex/collector.store`: `instances` None → giữ `instances_json` cũ (như `storage`). `_sync_host_services`: chỉ xoá dòng của host không còn trong tập khi `read_at` của dòng cũ hơn 7 ngày (`NBU_HOST_KEEP_DAYS = 7`).
2. **F2** Một lần đọc chỉ "đọc được" khi danh sách có đủ 5 tên `ESSENTIAL_NBU`. Thiếu tên / rỗng → trong collector coi như không xác định: lưu `services_json`, `error = "Thiếu dịch vụ trong phản hồi: <tên>"`, KHÔNG đặt `last_ok_at`, KHÔNG đổi `bad_streak`. `nbu_service_state`: level "ok" chỉ khi đủ 5 tên và cả 5 `RUNNING`; thiếu tên → level None, text nêu tên thiếu. Status khác RUNNING / STOPPED của dịch vụ thiết yếu → level None ("trạng thái lạ").
3. **F3** `collect_host_services`:
   - `NetBackupError` không có `status` (mạng / timeout) hoặc status 401 / 403 ở BẤT KỲ lời gọi nào → dừng vòng, ném lại (collector bắt ở ngoài, không đổi dòng nào).
   - status 404 cho services → trả `{"uuid": None, "services": None, "error": …, "kind": "unknown"}`; collector xoá `uuid` đã lưu để lượt sau tra lại `/config/hosts`, không đổi streak.
   - status ≥ 500 (vd NBU status 21) → `kind: "unreachable"` — chỉ loại này tính là problem khi `last_ok_at` có.
   - "Không thấy host trong /config/hosts" → `kind: "unknown"`, không tính problem.
   - Ngân sách tổng `SERVICE_BUDGET_SECONDS = 120` (đo bằng `time.monotonic()`); hết ngân sách thì các host còn lại không có trong kết quả (giữ dòng cũ).
   - `/config/hosts`: bỏ mục `nbuHostType == "CLIENT"`.
   - collector: `problem = (read đủ 5 tên và thiết yếu STOPPED) or (kind == "unreachable" and last_ok_at)`.
4. **Primary (Q1)**: `nbu_states_by_node(db, sources, now)` nhận `now` từ nơi gọi (`_source`, `inbox.flex_items`) và truyền `primary=True` cho host của instance `NetBackupMaster`; `nbu_service_state(row, now, primary=False)`: primary có thiết yếu STOPPED → level None, text "dịch vụ dừng: … (chưa có mẫu primary, chưa gán mức)"; lỗi không nối được vẫn "bad" như media.
5. **F5** `flex/collector`: `lastChecked` trong `services_json` dump bằng `timeutil.to_iso_utc`.
6. **F6** dữ liệu > 24 giờ: giữ mức tính như thường, text thêm tiền tố "Dữ liệu cũ từ <to_vn_str(read_at)>: ". `read_at` None → level None.
7. **F7**:
   - demo: mọi dịch vụ thiết yếu RUNNING, media có `spad` STOPPED (không thiết yếu) → demo AN TOÀN; `host_services_payload` dùng `short_name`.
   - `orphans.py` nhóm `netbackup` thêm `nbu_host_service` (theo `nbu_key`).
   - issue `nbuService` mang thêm `stopped` (list) để `_actions` không tách tiêu đề; giữ `_issue` cho các kind khác như cũ (thêm khoá tuỳ chọn được, kiểm `report_flex` / `excel_flex` không vỡ).
8. **Tài liệu**: đoạn "Dịch vụ NetBackup" thêm: đếm theo lượt đồng bộ (bấm đồng bộ tay liên tiếp cũng tính), primary chưa gán mức khi dịch vụ dừng, lỗi quyền / mạng của ICO không tính.
## Tiêu chí hoàn thành
- [ ] Test mới / sửa trong `test_flex_services.py` với số liệu cụ thể cho: F1 (instances lỗi giữ bản cũ; host vắng 1 ngày không bị xoá, 8 ngày bị xoá), F2 (phản hồi `{"data": {"id": "x"}}` → level None, `last_ok_at` không đổi), F3 (403 → ném, dòng không đổi; 404 → uuid xoá; 500 → unreachable; hết ngân sách bằng monkeypatch `time.monotonic`), primary STOPPED → None, F5 chuỗi có `Z`, demo 2 lượt → level ok.
- [ ] `cd backend && /tmp/venv312/bin/python -m pytest tests/test_flex_services.py tests/test_flex.py tests/test_flex_service.py tests/test_flex_inbox.py tests/test_flex_report.py tests/test_flex_wiring.py tests/test_orphans*.py tests/test_config_backup_registry.py -q` pass.
- [ ] pyflakes các file app đã sửa sạch (trừ cảnh báo cũ).
- [ ] Báo cáo diff + output thật. Không commit.
