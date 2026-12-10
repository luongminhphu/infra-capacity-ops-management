# B2b: sửa Gate 2 của B2 (xuất file sao lưu)
## Mục tiêu
Sửa các điểm G2-F1, F3, F4, F5, F6 trong `.vibe/CHALLENGES.md` (mục "Gate 2 B2"). Định dạng phải ổn định cho B3/B4.
## Phạm vi
- Được sửa: `backend/app/config_backup/{crypto,export,attachments}.py`, `backend/app/routers/config_backup.py`, `backend/tests/test_config_backup_export.py`, `frontend/js/api_client.js` (sinh lại nếu route đổi).
- KHÔNG sửa file khác.
## Yêu cầu
1. F1 `ciRef`: `{type, sourceKind, sourceKey, vcenterKey, name}` — đọc từ bảng `ci` / `ci_key` (xem `cmdb/models.py`, `cmdb/builder.py` để biết khoá nào builder dựng lại ổn định ở bản cài khác); bỏ `instanceUuid`. Test: `maint_window` scope ci trỏ vào CI host và CI physical_server.
2. F3 `crypto`: `_keys` chặn `ITERATIONS <= iterations <= 2_000_000`, `kdf` đúng tên, salt base64 giải ra đúng 16 byte; mọi lỗi kiểu / thiếu khoá / giải mã → `WrongPassphrase` (không lộ lỗi khác). Test 3 ca hỏng (iterations chuỗi, quá lớn, thiếu salt).
3. F6: dẫn xuất khoá một lần mỗi lần xuất; API cho B3: một hàm `derive(params, passphrase) -> Keys` rồi `seal/open_/mac/verify_mac` nhận `Keys` (giữ tên hàm hiện có nếu gọn, cập nhật nơi gọi).
4. F4 đính kèm: `plan` trả `[{part, firstId, lastId, files, bytes}]`; route lấy gói theo `?first=&last=` (hoặc giữ `{part}` nhưng gói được xác định bởi khoảng id ghi trong plan — chọn cách đơn giản, ổn định khi DB đổi giữa các lần tải); `part` chỉ truy vấn `spend_files` trong khoảng id (lọc SQL); `index.json` thêm `firstId`, `lastId`; blob ghi `ZIP_STORED`, `index.json` deflate.
5. F5: khi dialect là postgresql, phiên xuất dùng `REPEATABLE READ` (vd `db.connection(execution_options={"isolation_level": "REPEATABLE READ"})` trước truy vấn đầu, hoặc cách đúng với SQLAlchemy 2.0 — kiểm tài liệu / thử); SQLite bỏ qua.
## Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests/test_config_backup_export.py tests/test_config_backup_registry.py tests/test_api_catalog.py tests/test_frontend_api_usage.py -q` pass
- [ ] pyflakes sạch
