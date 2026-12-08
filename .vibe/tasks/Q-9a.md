# Q-9a: /simplify §6 — backend (hành vi giữ nguyên)
## Mục tiêu
Sửa các điểm `/simplify` tìm ra ở backend của thay đổi §6 (`git diff e1c5db2..HEAD`). Hành vi API / kết quả giữ nguyên; mọi test cũ pass.
## Quy tắc: CLAUDE.md 8, 11, 12. Skill `spend-module`.
## Phạm vi
- Được sửa: `backend/app/spend/{service,capex,importer,models,report,execution}.py`, `backend/app/routers/{spend,spend_import,spend_reports}.py`, `backend/app/report_spend.py`, `backend/app/excel_spend.py`, test spend tương ứng.
- KHÔNG sửa: frontend (Q-9b chạy song song), schema (không cột mới; index mới chỉ khi cần cho mục 7 — khai trên model, quy tắc 4).
## Việc
1. **Một đường xoá con của Opex**: helper `service.delete_opex_children(db, ids)` xoá bulk (`opex_id.in_(ids)`) OpexAttachment / OpexAsset / SpendReminderLog; `service.delete_opex` và `capex._delete_opex` / `delete_project` (bulk theo `opex_ids` sẵn có) dùng nó. Giữ nguyên việc file / blob / DocLink như hiện tại ở từng đường (không đổi hành vi xoá SpendFile của đường Capex).
2. **`service.unmark_renewed(db, pred, status, user, request, **detail)`** cạnh `mark_renewed`; hai khối khôi phục tiền nhiệm trong `importer.undo` gọi nó (audit `spend.opex.renew.undo` cùng shape, có `newCode` khi biết).
3. **Undo Opex**: kiểm file đính kèm bằng exists-query trong `work()` (sau `bump_version`, trước `delete_opex`) như nhánh Capex — không xoá rồi rollback.
4. **`_renew_statuses`** chỉ gọi khi lô có khoản với tiền nhiệm ngoài lô (lazy).
5. **`routers/spend_import.py`**: một helper cục bộ cho wrapper commit / rollback / threadpool / IntegrityError→409 dùng chung `commit` và `undo`.
6. **`CLOSED_STATUSES = ("renewed", "stopped")`** trong `spend/models.py`; dùng ở bulk, `update_opex`, `importer` (và nơi khác trong diff dùng cùng cặp).
7. **`importer.recent_batches`**: `GROUP BY import_batch` (count, min created_at) + lấy ≤ 3 mã mẫu mỗi lô bằng truy vấn giới hạn; kết quả JSON giữ nguyên shape.
8. **PDF / Excel không tính cashflow**: `execution.for_report` nhận cờ (vd `cashflow=False`) hoặc `fiscal_years=()` từ đường PDF / Excel; chỉ web JSON tính. JSON web giữ nguyên.
9. **Một nguồn số theo năm**: `build_budget_report` gộp `scheduled` / `paid` vào mỗi dòng `r["byYear"]` khi `execution.itemScope` (thiếu năm = 0); không itemScope thì không thêm hai khoá. `report_spend.py` / `excel_spend.py` đọc thẳng `y["scheduled"]`, `y["paid"]`, bỏ dict `paid`. Giữ `execution.byYear` (D1).
## Tiêu chí
- [ ] `cd backend && python -m pytest tests -q -k "spend or import or report"` pass; thêm 1 test cho mục 9 (byYear có scheduled/paid khi itemScope, không có khi lọc NCC) và 1 cho mục 7 (shape + số đếm).
- [ ] `python -m pyflakes` các file đã sửa sạch.
## Bẫy: không git stash / checkout / commit; không in env / secret.
