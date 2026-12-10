# B4b: sửa Gate 2 của B4 (rủi ro Cao)
## Mục tiêu
Xử lý F1–F5, Q1, Q2, A1, A3 trong `.vibe/CHALLENGES.md` mục "Gate 2 B4" — mục đó là đặc tả, đọc trước.
## Phạm vi
- Được sửa: `backend/app/config_backup/{attachments,relink,restore,registry}.py`, `backend/app/routers/config_backup.py`, `backend/tests/test_config_backup_{relink,restore,registry,export}.py`, `frontend/js/views/config_backup.js` (chỉ hiển thị `kept` / thông báo mới nếu cần), `docs/huong-dan-chi-tiet.md` (Q2), `frontend/js/api_client.js` (sinh, nếu đổi route).
- KHÔNG sửa: models, crypto, export (trừ nếu F1 cần), leader.
## Ghi chú
- F3: maint_window hiện là mode relink trong registry; cách gọn: restore.apply chèn dòng scope ≠ 'ci' (scope 'system' giữ scope_id vì systems giữ id), relink chỉ xử lý scope 'ci'. Đảm bảo idempotent và test registry còn đúng.
- A1: PostgreSQL 16 ở `/usr/lib/postgresql/16/bin`; dựng cluster ở `/tmp/icopg` (encoding UTF8, user postgres), chạy `DATABASE_URL="postgresql+psycopg2://postgres@/ico?host=/tmp/icopg&port=55432" python -m pytest tests/test_config_backup_relink.py tests/test_config_backup_restore.py tests/test_leader.py -q`, dừng + xoá khi xong.
## Tiêu chí
- [ ] `cd backend && python -m pytest tests/test_config_backup_relink.py tests/test_config_backup_restore.py tests/test_config_backup_export.py tests/test_config_backup_registry.py tests/test_owner_access.py tests/test_api_catalog.py tests/test_frontend_api_usage.py tests/test_frontend_markup.py -q` pass (SQLite) + kết quả PostgreSQL
- [ ] pyflakes sạch
