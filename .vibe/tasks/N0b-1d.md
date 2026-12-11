# N0b-1d: sửa Gate 2 của N0b-1b / 1c (họ trạng thái riêng cho Flex, hạn token, chống flap)

## Mục tiêu
Sửa các điểm trong CHALLENGES "Gate 2 N0b-1b/1c" (G3-F1…F8). Hành vi NetBackup trở lại như trước khi thêm Flex.

## Bối cảnh
- Đọc CHALLENGES "Gate 2 N0b-1b/1c" trước (có file:dòng cụ thể).
- Quy tắc CLAUDE.md 7, 11, 12. KHÔNG git stash / checkout / commit; không in biến môi trường.

## Phạm vi
- Được sửa: `backend/app/source_status.py`, `backend/app/routers/sources.py`, `backend/app/orphans.py` (nếu họ đổi tên), `backend/app/config.py` (`env_flex`), `backend/app/flex/collector.py`, `backend/app/inbox.py` (`flex_items`, `credential_items`), `frontend/js/views/sources.js` (nút chuyển env), `.env.example`, `CLAUDE.md` (dòng bản đồ code: "nhóm Backup" → "họ `flex`"), các test `backend/tests/test_flex*.py` + test mới cho NBU sync qua route.
- KHÔNG sửa: `correlation/`, `itsm/` (sửa đúng gốc là tách họ, không thêm ngoại lệ ở nơi tiêu thụ).

## Yêu cầu
1. (F1–F3) `source_status.FAMILIES["flex"] = "Flex Appliance"`; nguồn flex thuộc họ `flex` ở mọi nơi (`source_status`, `routers/sources.FAMILY_OF_KIND`, `_sync_task`, orphans nếu dùng họ). Họ `backup` chỉ còn NetBackup, bỏ nhánh `cfg.kind == "flex"` / gộp `{**_runs, **_states}` khỏi họ backup. Xoá khối kiểm `backup_kinds` trong `routers/sources.py::create` (mã NBU / Flex không cần khác nhau nữa). Chip trạng thái trên thanh trên (`app.js::renderSourceStatusChips`) tự theo `FAMILIES` — kiểm tra hiện chip "Flex Appliance" khi có nguồn; nếu chip được ẩn theo module, cho họ `flex` theo feature `backup` như họ backup.
   Test: tạo nguồn NetBackup demo qua UI → `POST /api/admin/sources/{id}/sync` → 200 ok; nguồn env NBU mã X + tạo nguồn UI NBU mã X → không 409 do Flex (theo hành vi trước); `correlation` fam_ok `backup` không bị nguồn flex lỗi làm sai (test nhỏ: nguồn flex state error, NBU ok → họ backup ok).
2. (F4) Bỏ đoạn ghi `DataSource.credential_expires` trong `flex/collector.py` (và test của nó). `inbox.credential_items`: thêm mục cho mỗi `FlexSourceState` của nguồn đang bật có `token_expires_at` ≤ hôm nay + `CREDENTIAL_WARN_DAYS` (cùng câu chữ / mức / `role="admin"` / `push=True` / `page="set-sources"` như dòng DataSource; key `_key("lc", "cred", "flex", source_key, lv)`); nếu dòng DataSource cùng nguồn có `credential_expires` do admin nhập thì giữ mục đó và bỏ mục từ token (không nhắc hai lần). Test: JWT exp trong 10 ngày → 1 mục warn; nguồn env (không có DataSource) cũng có mục; đổi token (state mới không còn exp) → mục mất.
3. (F5) `flex_items`: `n.error` không còn tạo mục riêng; chỉ thêm câu "Lần đọc gần nhất lỗi: …" vào mô tả khi node đã có lý do khác. Test: node chỉ có `error` → không có mục.
4. (F7) `routers/sources.py::import_env` bỏ qua kind flex (không lỗi); `sources.js` không hiện nút "Chuyển từ biến môi trường" cho nguồn flex env; `config.env_flex` cho host qua `validate_host` (host sai → bỏ nguồn đó, ghi log cảnh báo không chứa token) và đọc `FLEX_i_CA_CERT` như nguồn HTTPS khác có CA; `.env.example` dời khối FLEX xuống sau toàn bộ khối NETBACKUP.
5. (F8) mô tả linh kiện dùng `c.state or c.status or "lỗi"`.

## Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests -q --deselect "tests/test_pdf_fill.py::test_every_pdf_page_is_full[backup-pdf]"` pass.
- [ ] `python -m pyflakes` sạch trên file sửa; `node --check` JS sửa; `gen_api_client.py` không đổi.
