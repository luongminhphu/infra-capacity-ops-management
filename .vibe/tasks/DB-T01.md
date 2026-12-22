# DB-T01: Thưa lịch sử kiểm kê theo khung 6 giờ VN
## Mục tiêu
Lần đọc kiểm kê (snapshot run) cũ hơn `snapshots_full` ngày chỉ giữ lần đọc tốt đầu tiên mỗi khung 6 giờ giờ VN cho mỗi
(vcenter_key, source); phần còn lại bị xoá cả run (run + VM + host + cluster + findings), trong lượt dọn hằng ngày sẵn có.
## Bối cảnh cần biết
- Quyết định: D1, D8 trong `.vibe/PLAN.md` (đọc kỹ D1). Challenge C-01, C-02, C-08 trong `.vibe/CHALLENGES.md`.
- Quy tắc CLAUDE.md: 4 (không đổi schema — task này KHÔNG thêm cột / bảng), 8, 11 (test số cụ thể), 12 (dùng helper có sẵn).
- Code sẵn có: `backend/app/collectors/retention.py` (`purge_snapshots`, `_protected_run_ids`, `CHILD_MODELS`, ngân sách
  `TIME_BUDGET_S` / `PAUSE_S`, `counts["more"]`, `purge_all`), `backend/app/retention_policy.py` (`SPECS`, `Spec.keep`, `scan`,
  `_keep_newest_runs`, `_s`), `backend/app/config.py` (`snapshot_retention_months`), `backend/app/timeutil.py`
  (`to_vn_date`, `vn_to_utc`, `VN_TZ`).
## Phạm vi
- Được sửa: `backend/app/collectors/retention.py`, `backend/app/retention_policy.py`, `backend/app/config.py`, `k8s/01-configmap.yaml`
  (thêm `SNAPSHOT_FULL_DAYS: "14"` cạnh `SNAPSHOT_RETENTION_MONTHS` nếu có, comment tiếng Việt "0 = không thưa"),
  `backend/tests/test_retention.py`, `backend/tests/test_retention_policy.py`, `.env.example` (nếu có liệt kê biến retention).
- KHÔNG được sửa: models / database.py / frontend / mọi file khác.
## Yêu cầu chi tiết
1. `config.py`: `snapshot_full_days: int = Field(default=14)` cạnh `snapshot_retention_months`, comment: 0 = không thưa.
2. `retention_policy.SPECS`: thêm Spec `snapshots_full` ngay sau `snapshots`: nhãn "Lịch sử kiểm kê giữ đủ mọi lần đọc",
   nhóm GROUPS[0], unit "ngày", default `_s("snapshot_full_days", 14)`, min 0, max 60, note "Cũ hơn: giữ 1 lần đọc mỗi 6 giờ. 0 = không thưa.",
   job "retention", counter "thinned_runs", `will_unit` "lần đọc (kèm dòng VM / host)". `targets` = SnapshotRun/started_at.
   `scan` cho loại này phải đếm `willDelete` bằng ĐÚNG hàm chọn id cần xoá mà purge dùng (cùng mốc đầu ngày VN, cùng trừ run được
   bảo vệ) — ví dụ một hàm `thin_victims(db, full_days, now) -> list[id]` trong `collectors/retention.py` dùng cho cả hai; `scan`
   rẽ nhánh theo key là chấp nhận được. Lưu ý `scan` đã coi value ≤ 0 là `disabled`.
   `scan.willDelete` của Spec `snapshots` (6 tháng) không đổi.
3. `collectors/retention.py`: hàm thuần `thin_keep(runs, cutoff)` nhận list (id, vcenter_key, source, status, started_at) → set id giữ:
   với run `started_at < cutoff`, `source != 'import'`: nhóm theo (vcenter_key, source, ngày VN, khung = giờ VN // 6), giữ run
   `status == 'ok'` có `started_at` nhỏ nhất (tie → id nhỏ). Run lỗi trong vùng thưa không được giữ. `cutoff` = đầu ngày VN của
   (now − N ngày) (`vn_to_utc(to_vn_date(now) - timedelta(days=N))`). Dùng `started_at` (SnapshotRun không có captured_at; ghi
   comment một dòng lý do: dòng con ghi cùng lượt nên lệch giây).
4. `purge_snapshots(db, months, now, chunk, budget_s, pause_s, full_days=0)`: sau phần xoá theo tháng (giữ nguyên), nếu `months > 0`
   và `full_days > 0`: đọc mọi run `started_at < cutoff` (chỉ cột cần, một truy vấn), tính `thin_keep`, xoá các run không giữ và
   không nằm trong `_protected_run_ids` theo đúng cùng vòng chunk / ngân sách / `more` / commit mỗi chunk như phần tháng (tách vòng
   xoá theo danh sách id thành helper dùng chung cho cả hai phần, không chép). Đếm `counts["thinned_runs"]`. Một ngân sách chung
   cho cả hai phần. Log info một dòng khi có xoá.
5. `purge_all`: truyền `full_days=v["snapshots_full"]`; `months=0` (override / env) thì không thưa.
6. Test (số cụ thể):
   - `thin_keep` thuần: 2 nguồn × 30 ngày × 24 run mỗi giờ tròn UTC, `now` cố định → mỗi nguồn: run ≥ cutoff không thuộc vùng thưa;
     vùng thưa giữ đúng 4 run / ngày VN đủ; run `import` giữ; run lỗi đầu khung bị bỏ và run ok kế tiếp được giữ;
     run 23:30 UTC rơi vào khung 06–12 của ngày VN hôm sau.
   - `purge_snapshots(..., full_days=14)` trên SQLite: số run còn lại mỗi nguồn = số run ≥ cutoff + 4 × số ngày VN đủ trong vùng thưa
     (+ khung lẻ ở ngày VN đầu nếu có — tính chính xác trong test, ghi rõ), dòng VM của run bị xoá cũng mất, run tốt mới nhất của
     nguồn đã ngừng poll vẫn còn; `full_days=0` không xoá; gọi lần hai idempotent (0 xoá); ngân sách 0 s → `more = 1`.
   - `retention_policy`: `validate({"snapshots_full": 0})` hợp lệ, 61 lỗi; `scan` với value 14 đếm `willDelete` = đúng số run purge sau đó xoá;
     env `SNAPSHOT_FULL_DAYS=0` (monkeypatch get_settings / env + cache_clear như test sẵn có) → `values(db)["snapshots_full"] == 0`.
   - Run bắt đầu 22:59 UTC (05:59 VN) thuộc khung 00–06; run 23:00 UTC thuộc khung 06–12.
## Tiêu chí hoàn thành (phải chạy được)
- [ ] `cd backend && python -m pytest tests/test_retention.py tests/test_retention_policy.py -q` pass
- [ ] `python -m pyflakes app/collectors/retention.py app/retention_policy.py app/config.py` sạch
- [ ] `python -m pytest tests -q -k "retention or history or annual or fulfil or mcp"` pass
## Ghi chú / bẫy đã biết
- Không đọc toàn bộ dòng VM để chọn run; chỉ bảng `snapshot_runs`.
- `_protected_run_ids` phải luôn được trừ ra (kể cả trong vùng thưa).
- `PAUSE_S` thực trong test đặt 0.
- UI / comment code tiếng Anh, nhãn tiếng Việt có dấu.
