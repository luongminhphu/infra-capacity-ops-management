# DB-T03: Cảnh báo dung lượng CSDL (backend)
## Mục tiêu
D6 + D9 trong `.vibe/PLAN.md`: đo kích thước PostgreSQL mỗi ngày ở leader, lưu vào `metrics` kind `db`, nguồn Inbox mới
`database` ("Cơ sở dữ liệu", chỉ admin) với 5 điều kiện, quy tắc cảnh báo để đi qua kênh sẵn có, API đọc / sửa ngưỡng (admin).
## Bối cảnh cần biết
- Đọc kỹ D6, D9 và C-06, C-07, C-10, C-14 trong `.vibe/CHALLENGES.md`.
- Mẫu sẵn có: `inbox.blob_items` (nguồn admin chỉ đọc số đã lưu), `inbox.PROVIDERS`, `inbox.SOURCE_LABELS`, `alert_rules._RULES`,
  `ops_alerts` (`PUSH_SOURCES` — tên nguồn phải khớp đúng `database`), `metrics.record` / `series` / `linear_forecast`,
  `retention_policy._sizes` / `_limit_time` (statement_timeout 8 s), `jobruns.timed`, `scheduler.scheduler_loop`.
- Quy tắc CLAUDE.md: 4 (không bảng / cột mới), 5 (nhãn tiếng Việt), 7 (`require_admin`, không log secret), 12, 13
  (route mới có `summary=` tiếng Việt, tag `retention`; chạy `python backend/scripts/gen_api_client.py`).
## Phạm vi
- Được sửa / tạo: `backend/app/db_health.py` (mới: đo + đánh giá thuần + mục Inbox), `backend/app/inbox.py` (SOURCE_LABELS +
  PROVIDERS, gọi `db_health.items`), `backend/app/alert_rules.py` (_RULES), `backend/app/collectors/scheduler.py` (một bước
  `dbsize` ngay TRƯỚC bước `retention`, bọc try như các bước khác), `backend/app/routers/retention.py` (GET/PUT `/alerts`),
  `backend/app/config.py` (`db_volume_gb: str = ""`), `k8s/01-configmap.yaml` + `.env.example` (`DB_VOLUME_GB`),
  `frontend/js/api_client.js` (chỉ qua gen script), test mới `backend/tests/test_db_health.py`.
- KHÔNG sửa: models, database.py, frontend view (T-04 làm), `events.SOURCES`.
## Yêu cầu chi tiết
1. Cài đặt (app_settings, mỗi khoá một dòng, value ≤ 255): `retention.alert.volume_gb` (số, GiB, rỗng = theo env),
   `retention.alert.warn_pct` 70, `.bad_pct` 80, `.crit_pct` 90, `.table_growth_pct` 50, `.table_min_mb` 500. Hàm `settings(db)` đọc một
   truy vấn (LIKE prefix) + mặc định; volume = override > env `DB_VOLUME_GB` parse khoan dung (`"19"`, `"19.5"` → số; rỗng / `"20Gi"`
   / ≤ 0 → None, không crash; log warning một lần nếu sai dạng). `validate` cho PUT: % tăng dần trong (0, 100), volume 1–100000 hoặc null.
2. Đo `measure(db, now)` (chỉ PostgreSQL; SQLite → trả None, không ghi): `pg_database_size`, top 15 bảng `pg_total_relation_size`,
   `n_dead_tup` / `n_live_tup` của 15 bảng đó (một truy vấn join `pg_stat_user_tables`), dưới `_limit_time`. Ghi `metrics.record(db, "db",
   [("total","bytes",…), (<bảng>,"bytes",…), (<bảng>,"dead",…), (<bảng>,"live",…)])`. `maybe_measure()`: leader-safe (gọi qua
   `jobruns.timed("dbsize", …, none_is="skipped")` trong scheduler), tối đa một lần / ngày VN — cổng bằng `max(MetricPoint.at)` kind `db`
   (không biến toàn cục đơn thuần, để hai pod / restart không đo hai lần trong ngày; đo hai lần cũng vô hại). Không bao giờ raise.
3. `items(db)` (provider Inbox `database`, `role="admin"`, KHÔNG hỏi `pg_*`, chỉ đọc metrics + job_runs):
   1. % = total / (volume GiB × 1024³): ≥ crit → `crit`, `alert_key` `db|total|crit`; ≥ bad → `bad`; ≥ warn → `warn`; hai mức sau
      `alert_key` `db|total`. Facts: đang dùng (GB, vi-VN), dung lượng khai, %. Chi tiết nêu: "Dung lượng file chỉ giảm sau
      VACUUM FULL / pg_repack chạy tay." Chưa khai volume → một mục `warn` "Chưa khai dung lượng volume CSDL" (key `db|novolume`).
   2. Dự báo: `linear_forecast` trên chuỗi `total` 90 ngày (cần ≥ 7 điểm ngày), mốc = crit % × volume: < 30 ngày `bad`, < 90 `warn`
      (key `db|forecast`). Không khai volume → bỏ.
   3. Bảng: so điểm mới nhất với điểm ≈ 7 ngày trước: tăng > growth % và mới nhất > min MB → `warn` (key `db|table|<bảng>`), nêu loại
      retention liên quan nếu bảng thuộc `retention_policy._tables(spec)` của một spec.
   4. Autovacuum chậm: 3 lần đo gần nhất đều dead > 20 % (dead/(live+dead)) và dead > 1 000 000 → `warn` (key `db|vacuum|<bảng>`).
   5. Job: `retention` hoặc `metrics` không có `job_runs.status == "ok"` trong 48 giờ, hoặc mọi lần ok trong 72 giờ của `retention`
      đều có counter `more == 1` → `bad` (key `db|job|<job>`). Chỉ xét khi đã có ít nhất một `job_runs` của job đó (cài mới không báo).
   Không có số đo (SQLite / chưa đo) → chỉ điều kiện 5.
   Đánh giá dồn vào hàm thuần `evaluate(points…, settings, now)` để test không cần DB nếu gọn.
4. `inbox.SOURCE_LABELS["database"] = "Cơ sở dữ liệu"`, PROVIDERS `("database", db_health.items, False)`; `alert_rules._RULES["database"]
   = (" (dung lượng, dọn dữ liệu)", True, "warn")`.
5. Router: `GET /api/admin/retention/alerts` → `{settings, envVolumeGb, measuredAt, totalBytes, volumeBytes, pct, tables:[{name,bytes,deadPct}],
   history:[{at, bytes}] 90 ngày, items}`; `PUT /api/admin/retention/alerts` body các khoá trên → validate, lưu, audit `retention.alert.update`
   (theo `_audit` sẵn có). Cả hai `require_admin`, `summary=` tiếng Việt. Chạy gen_api_client.
6. Test `backend/tests/test_db_health.py` số cụ thể: volume 100 GiB + total 91 GiB → `crit` + key `db|total|crit`; 81 → `bad` key `db|total`;
   69 → không mục; env "20Gi" → None + mục novolume; forecast 10 điểm ngày tăng 1 GiB/ngày từ 70 → `bad`; bảng 400→700 MB trong 7 ngày → warn,
   400→550 → không; dead 25 % × 2 triệu ba lần → warn, hai lần → không; job retention ok cuối 50 giờ trước → `bad`; route GET/PUT 403 non-admin,
   PUT % không tăng dần → 422. `test_owner_access`, `test_api_catalog`, `test_frontend_api_usage`, test inbox / alert_rules / ask_ico / mcp hiện có pass.
## Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests -q -k "db_health or inbox or alert or owner_access or api_catalog or frontend_api or ask_ico or mcp or retention"` pass (dán output)
- [ ] `python -m pyflakes` các file .py đã sửa sạch; `git diff --stat frontend/js/api_client.js` chỉ có 2 hàm mới
## Ghi chú
- Số hiển thị trong chuỗi mục Inbox theo vi-VN (helper `_num` sẵn có trong inbox.py hoặc `shared`). Không commit.
