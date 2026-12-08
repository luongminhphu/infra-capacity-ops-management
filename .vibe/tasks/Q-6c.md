# Q-6c: Sửa Gate 2 của bulk Opex + hoàn tác nhập (F1–F5)
## Mục tiêu
Đóng 5 finding Gate 2 (xem `.vibe/CHALLENGES.md` mục "Gate 2 Q-6a1 + Q-5c"), mỗi finding một test có số liệu.
## Bối cảnh
- D2, D4 (PLAN.md). Quy tắc CLAUDE.md 11, 12. Skill `spend-module`.
## Phạm vi
- Được sửa: `backend/app/routers/spend.py` (bulk), `backend/app/spend/service.py` (helper `checked_*`), `backend/app/spend/importer.py` (`undo`), `backend/app/routers/spend_import.py` nếu cần, `backend/tests/test_spend_opex_bulk.py`, `backend/tests/test_spend_import_undo.py`, đoạn Opex / Hoàn tác trong `docs/huong-dan-chi-tiet.md` (1 câu cho F1).
- KHÔNG sửa: frontend (Q-6a2 đang chạy trên `spend.js` / `modules.css`), schema.
## Yêu cầu
1. F1 bulk: nếu `set` có `categoryId` / `costCenterId` / `ownerName` và lô có khoản `capex.is_managed(item)` → 409 "Khoản sinh từ dự án Capex: sửa ở dự án — <mã>". `ownerEmail` cho qua. F1 undo: nhánh Capex giữ dự án (lý do "Khoản Opex sinh ra đã được sửa — giữ lại.") khi bất kỳ Opex sinh ra có `row_version > 1`.
2. F2: Opex — bỏ truy vấn `attached` trước vòng lặp; trong savepoint, nếu `delete_opex` trả file ≠ rỗng thì raise 409 "Đã có file đính kèm — giữ lại." (rollback savepoint, không xoá blob). Capex — chuyển kiểm `with_files` vào trong `work()` của savepoint.
3. F3: bộ lọc `reminded` tính `status IN ("sent", "pending", "unknown")` (đọc đúng tên trạng thái trong `spend/models.py` / `reminders.py`).
4. F4: `checked_category` / `checked_cost_center` bắt `TypeError` / `ValueError` → `_bad(...)` cùng field; bulk: giá trị `set` không phải `str` / `int` / `None` (bool cũng loại) → 400.
5. F5: truy vấn bulk `order_by(OpexItem.id)`.
## Tiêu chí hoàn thành
- [ ] Test mới: bulk đổi categoryId trên khoản managed → 409, đổi email trên khoản đó → 200; undo Capex sau khi bulk sửa email Opex sinh ra → giữ dự án; undo Opex có file tải lên (kiểm trong savepoint) → giữ, blob còn; nhắc hạn `pending` → giữ; `categoryId:"abc"` → 400 (cả PUT đơn lẻ); `ownerName:{"a":1}` → 400.
- [ ] `cd backend && python -m pytest tests -q -k "spend or import"` pass; `python -m pyflakes` các file .py đã sửa sạch.
## Bẫy
- Không git stash / checkout / commit; không in biến môi trường / secret.
