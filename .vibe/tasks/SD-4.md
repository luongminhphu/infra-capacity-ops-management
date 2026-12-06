# SD-4: /simplify cho tính năng so sánh hệ thống
## Mục tiêu
Gọn code đã viết ở SD-1..SD-3, hành vi giữ nguyên (trừ mục 5 — nới kiểm nhãn).
## Phạm vi
- Được sửa: `backend/app/owners/inventory.py`, `backend/app/excel_systems.py`, `backend/app/routers/owners.py`, `backend/app/owners/mail_drafts.py`, `backend/tests/test_system_diff.py` (chỉ khi cần theo mục 4/5), docs đoạn so sánh nếu mục 5 đổi câu.
## Yêu cầu
1. inventory: bỏ `_chunks`, dùng `itertools.batched(ids, 500)` (Python ≥ 3.12; `.in_()` nhận tuple). Áp cho cả vòng `range(0, len(sids), 500)` trong `build()`.
2. inventory `_baseline` trả `(campaign, cids)` (hoặc None) để `_apply_diff` không gọi lại `review.campaign_ids`. Chọn tay theo nhãn cũng tính cids.
3. inventory `_apply_diff`:
   - helper một dòng `_vkey(vc, name) -> (vc, (name or "").lower())` dùng cho mọi khoá tên (VM hiện tại và review item).
   - bỏ `removed_all` / `_sid` / `gone`: khi gán reason, lặp `for s in out: for row in s["removed"]`; tập id = ci_id khác None của các dòng removed; `vm_ip.attach` trên danh sách dẫn xuất.
   - gộp hai vòng chunk (Ci.status, SystemMember) thành một vòng.
   - giảm lồng: hệ thống `baselineMissing` → đặt diffTotals 0/0 rồi `continue`.
4. mail_drafts: `owners(..., compare: bool = False)`; chỉ route tải bản nháp (`mail_drafts/download` trong routers/owners.py — hai chỗ gọi tải .eml / .zip) truyền `compare=True`; danh sách / xem trước không so. Kiểm `eml()` vẫn nhận `baseline` (khi không so → không có khoá → file như cũ).
5. routers/owners.py `report_xlsx`: bỏ regex; `compare` chỉ kiểm độ dài (Query max_length=16 sẵn có, rỗng → coi như không truyền); "0" → tắt; còn lại là nhãn (nhãn kỳ có thể có dấu cách / chữ Việt). Bỏ `import re` nếu thừa. Sửa test "bad!" → 400 thành kiểm nhãn không tồn tại → 404 (đã có) và chuỗi > 16 → 422. Sửa docs nếu nhắc 400.
6. excel_systems: dòng Tổng cộng `sum(s["diffTotals"][…] for s in systems)` (bỏ lọc baselineMissing — đã 0); vòng tô dùng dict `{"gone": (gone_font, None), "new": (new_font, new_fill), "newMoved": (new_font, new_fill)}`; inline `cmp = bool(base)` nếu gọn hơn.
## Không làm (ghi lại)
- `_chunks` ở itsm/fulfil.py, cmdb/registry.py (ngoài diff), hook style theo dòng trong `_write_rows`, gộp `review._prev_decisions` với mốc so (khác quy tắc), `ReviewItem.signals_dict`, PDF có so sánh.
## Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests -q -k "owner or system or review or mail or report_center" -p no:warnings` pass; `python -m pyflakes` các file nguồn sửa sạch.
