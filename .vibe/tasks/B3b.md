# B3b: sửa Gate 2 của B3 (rủi ro Cao)
## Mục tiêu
Xử lý F1–F7, Q2, A1–A3 trong `.vibe/CHALLENGES.md` mục "Gate 2 B3" — đọc mục đó trước, nó là đặc tả.
## Phạm vi
- Được sửa: `backend/app/config_backup/restore.py`, `backend/app/leader.py`, `backend/app/collectors/scheduler.py`, `backend/app/spend/reminders.py`, `backend/app/routers/config_backup.py`, `backend/tests/test_config_backup_restore.py`, `backend/tests/test_leader.py`; registry.py chỉ nếu cần đổi mode xcheck_finding (thêm mode `upsert` natural_key `code` + cột được ghi) — cập nhật test registry tương ứng.
- KHÔNG sửa: models, export/crypto.
## Yêu cầu
1. F1: xcheck_finding upsert theo `code` (cập nhật chỉ `state`, `ignored_*`/cột quyết định bỏ qua; chèn mới không id). Test: đích có finding open id=1 + file có ignored id=1 khác code → OK; cùng code → dòng đích thành ignored.
2. F2: preview `warnings` thêm số `system_members` (manual / tự động) và `review_items` / `owner_proposals` ở đích sẽ bị ảnh hưởng, câu tiếng Việt nêu cách lấy lại ("Gán lại VM" sau khi khôi phục; gán tự động chạy lại ở vòng đồng bộ sau). Trong apply: chụp `review_items.id→system_id`, `owner_proposals.id→system_id` trước xoá; sau chèn, UPDATE lại cho id hệ thống còn tồn tại. Test.
3. F3/F5: `leader.py` — khoá maintenance hai chế độ trên PostgreSQL: `shared` (pg_advisory_lock_shared, chờ được, giữ suốt) cho vòng poll leader (bọc toàn bộ thân một vòng trong scheduler, gồm sync + các bước leader) và `reminders.tick`; `exclusive` (pg_try_advisory_lock) cho restore → không lấy được = 409. Connection riêng; unlock lỗi thì `conn.invalidate()`. SQLite: giữ cơ chế threading tương đương (RLock đếm shared). Bỏ `maintenance_active`. Kiểm `run_syncs` (sync tay nền) có đi qua chỗ giữ shared không; nếu không, bọc nó.
4. F4: không `logger.exception` với lỗi SQLAlchemy; log `type(exc).__name__`, bảng đang ghi, `str(getattr(exc,'orig',exc))[:300]`. Test: lỗi giữa chừng không có `password_hash`/tham số trong log (caplog).
5. F6: user MỚI chèn kèm `external_id` của file; user đã có vẫn không ghi.
6. F7: đọc `manifest.json` (giới hạn kích thước) + kiểm app/format/kdf/HMAC trước, rồi mới đọc các mục khác.
7. Q2: liệt kê cache bị `_invalidate_caches` xoá và TTL mỗi cái (ghi trong báo cáo). Cache không TTL: nếu module đã có cơ chế TTL thì đặt TTL ngắn; không thì báo lại, không tự chế cơ chế mới.
8. A1: dựng PostgreSQL 16 tạm (`/usr/lib/postgresql/16/bin/initdb` vào thư mục scratch trong /tmp, `pg_ctl -o "-p 55432 -k /tmp/..."`, user thường nếu root bị cấm → dùng `su postgres` / `runuser` nếu cần), chạy `DATABASE_URL=postgresql+psycopg2://...@/...?host=/tmp/... python -m pytest tests/test_config_backup_restore.py tests/test_config_backup_export.py tests/test_leader.py -q`. Sửa lỗi PG phát hiện được. Dừng cluster khi xong. Nếu không dựng được → báo rõ lý do, không giả.
9. A2: đọc CHECK của spend_notify_channels, đảm bảo bỏ kênh đúng cho mọi kind cần webhook_enc. A3: ghi job nào trích lại spend_file_text sau khi mất.
## Tiêu chí
- [ ] `cd backend && python -m pytest tests/test_config_backup_restore.py tests/test_config_backup_export.py tests/test_config_backup_registry.py tests/test_leader.py tests/test_owner_access.py tests/test_api_catalog.py tests/test_frontend_api_usage.py -q` pass (SQLite) + kết quả chạy PostgreSQL
- [ ] pyflakes sạch các file đã sửa
