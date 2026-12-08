# Q-5b: Hoàn tác lần nhập Excel Opex / Capex (X-2)
## Mục tiêu
Người nhập (editor trở lên) hoàn tác được một lần nhập Opex hoặc Capex của chính mình trong 24 giờ: xoá các mục chưa ai đụng, giữ lại mục đã đụng kèm lý do — ngay ở kết quả nhập hoặc ở "Lần nhập gần đây của tôi" trên trang Nhập Excel.
## Bối cảnh cần biết
- **PLAN.md D2 (đọc kỹ, là đặc tả)**, D19 (HISTORY), D20 (NCC + lỗ mã chấp nhận). CHALLENGES F1–F4.
- Q-5a đã có `service.delete_opex(db, item, user, request, keep_doc_links=False)` (trả list `SpendFile` để xoá blob sau commit) và `capex.delete_project(db, p, user, request, keep_doc_links=False)` — guard ném `HTTPException(409, …)`. Undo gọi với `keep_doc_links=True`, bắt HTTPException → "giữ lại + lý do (detail)".
- Importer: `backend/app/spend/importer.py` (`commit` ~718, `_opex_commit` ~403-431 có nhánh `predecessorCode` gọi `mark_renewed`, `_capex_commit` ~545-566 gọi `capex.reconcile` sinh Opex `origin=capex`, `_claim_import_lock` ~702-716). Router `backend/app/routers/spend_import.py`. UI `frontend/js/views/spend_import.js`.
- `service.bump_version(db, obj, expected=…)` (đọc chữ ký thật). Audit `spend.opex.renew` có `status: [before, after]`.
- Quy tắc CLAUDE.md: 4 (cột mới nullable trong dict `additive` của `database.py::ensure_schema()` + khai trên model; SQLite + PostgreSQL), 7 (`require_spend("editor")`, `get_current_user`-scope), 11 (test số), 12, 13 (gọi API qua `api.*`; route mới có `summary=` tiếng Việt ≤ 80 ký tự + tag hợp lệ; chạy `python backend/scripts/gen_api_client.py` và giữ kết quả), 5 (UI tiếng Việt).
- Skill: `spend-module`, `web-layout`.
## Phạm vi
- Được sửa: `backend/app/spend/models.py` (cột `import_batch` String(32) nullable, có index, trên `OpexItem` + `CapexProject`), `backend/app/database.py` (dict `additive`), `backend/app/spend/importer.py`, `backend/app/routers/spend_import.py`, `frontend/js/views/spend_import.js`, `frontend/js/api_client.js` (sinh), `frontend/css/modules.css` (cuối file nếu cần), test mới `backend/tests/test_spend_import_undo.py`, `docs/huong-dan-chi-tiet.md` (mục Nhập Excel, vài câu).
- KHÔNG sửa: `spend/service.py`, `spend/capex.py` (dùng hàm có sẵn; nếu thật thiếu thì báo), `spend/fiscal.py`, `execution.py`, `report.py`, `budget_plan.py`, `payments.py`, `frontend/js/views/spend.js`, `ui.js`, hợp đồng / đợt (không có undo).
## Yêu cầu chi tiết
1. Commit nhập Opex / Capex sinh một mã lô (vd `secrets.token_hex(8)`), ghi `import_batch` lên mọi `OpexItem` / `CapexProject` tạo ra (cả Opex do `capex.reconcile` sinh ra trong lần nhập Capex — hoặc nhận diện chúng qua `capex_project_id`, chọn cách đúng và ghi lý do); response commit thêm `batch`. Kind contract: không có `batch`.
2. `GET /api/spend/import/batches` (editor): các lô Opex / Capex của chính người gọi trong 24 giờ (gom theo `import_batch` + `created_by`): kind, thời điểm, số mục còn, vài mã đầu. Không N+1 (một truy vấn gom mỗi bảng).
3. `POST /api/spend/import/undo` body `{batch}` (editor):
   - Lấy `_claim_import_lock(db, kind)`.
   - Lấy dòng theo `import_batch = batch AND created_by = user.username AND created_at >= now − 24h` (kiểm trên DB, không tin client). Không có dòng → `{deleted: [], kept: []}` (gọi lần 2 không lỗi).
   - Opex: xoá theo thứ tự ngược `start_date`; mỗi dòng `bump_version(expected=1)` trước (0 dòng / lệch → giữ "Đã có người sửa"); có nhắc hạn đã gửi (`SpendReminderLog`) → giữ; gọi `service.delete_opex(…, keep_doc_links=True)` bắt HTTPException → giữ + detail. Xoá kế nhiệm: tiền nhiệm (không thuộc lô) nếu vẫn `renewed` thì trả về trạng thái trước (đọc audit `spend.opex.renew` của chính lần nhập này, hoặc trạng thái hợp lý `active` — ghi rõ cách chọn), `bump_version` + audit.
   - Capex: dự án `row_version` ban đầu (bump expected) → `capex.delete_project(…, keep_doc_links=True)`; HTTPException → giữ + detail.
   - Một transaction; blob của file (nếu có) xoá sau commit như route xoá. Audit `spend.import.undo` (+ mỗi xoá mang `source="import-undo"` nếu hàm audit nhận thêm trường).
   - Trả `{deleted: [codes], kept: [{code, reason}]}`.
4. UI `spend_import.js`: kết quả nhập có nút "Hoàn tác lần nhập" khi response có `batch` (xác nhận trước, nêu: mã đã cấp không dùng lại, NCC tạo mới giữ lại); khối "Lần nhập gần đây của tôi (24 giờ)" với nút Hoàn tác mỗi lô; kết quả "Đã xoá N · Giữ lại M" + danh sách lý do. Theo MASTER §6, chạy `ui_audit.js` 1440 + 390.
5. Test (`test_spend_import_undo.py`, số liệu cụ thể): nhập 3 Opex, sửa 1 → undo xoá 2 giữ 1 (lý do); người khác gọi → xoá 0; dòng quá 24 giờ (sửa `created_at`) → xoá 0; gọi lần 2 → rỗng; có `predecessorCode` trỏ khoản cũ → sau undo khoản cũ hết `renewed`; nhập Capex Đã duyệt (sinh Opex) → undo xoá cả dự án + Opex sinh ra, nếu một Opex sinh ra đã sửa → giữ dự án; Opex có liên kết hồ sơ chứng từ (`DocLink`) → giữ, liên kết còn nguyên; editor khác vai trò viewer → 403.
## Tiêu chí hoàn thành (phải chạy được)
- [ ] `cd backend && python -m pytest -q tests/test_spend_import_undo.py tests/test_spend_import.py tests/test_spend_import_contracts.py tests/test_api_catalog.py tests/test_frontend_api_usage.py tests/test_owner_access.py` pass
- [ ] `python -m pyflakes` các .py sửa; `node --check frontend/js/views/spend_import.js`
- [ ] `ui_audit.js` trang Nhập Excel 1440 + 390 sạch (demo cổng riêng, tắt khi xong)
## Ghi chú
- Hai coder khác đang sửa song song file ngoài phạm vi. Không commit. Không in biến môi trường hay bí mật.
