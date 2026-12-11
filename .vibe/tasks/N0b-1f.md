# N0b-1f: /simplify N0b — backend
## Mục tiêu
Sửa các điểm `/simplify` tìm ra ở backend Flex, giữ nguyên hành vi. Ngoại lệ có chủ đích: đơn vị bytes thống nhất kiểu nhị phân (mục 2) và nguồn có trạng thái "stale" (mục 3).
## Bối cảnh
- Quy tắc CLAUDE.md 4 (các bảng flex_* chưa phát hành, PR N0b chưa merge → được bỏ cột), 7, 8, 12.
- Frontend do task N0b-1g làm song song: KHÔNG sửa file trong `frontend/`.
## Phạm vi
- Được sửa: `backend/app/flex/*.py`, `backend/app/inbox.py` (`flex_items`, `credential_items`, `_bytes_text`), `backend/app/report_flex.py`, `backend/app/excel_flex.py`, `backend/app/sources.py` (nhánh test Flex), `backend/app/source_status.py` (lambda `keys`), và test `backend/tests/test_flex*.py`, `test_backup_diagnose_flex.py`.
- KHÔNG sửa: `frontend/`, `backup/diagnose.py` (trừ khi cần đổi tên gọi `diagnose_hw`), schema của bảng ngoài flex_*.
## Yêu cầu
1. **Một nguồn luật cho trang và Inbox.**
   - Trong `flex/service.py` thêm `node_reasons(n, comps, now) -> list[(level, kind, text, since)]` và `capacity_of(st) -> {total, allocated, available, reserved, pct, level} | None` (parse `storage_json` một lần, `pct` làm tròn 1 chữ số, `level = capacity_level(pct, available)`).
   - `_node_out` / `_capacity` và `inbox.flex_items` cùng gọi hai hàm này. `flex_items` chỉ map sang `item()`; giữ key, page, câu chữ hiện có của Inbox nếu test đang kiểm.
   - Bỏ việc `service.py` import hàm private của inbox (`_num`, `_bytes_text`, `_key`). Định dạng số dùng `shared.text.vn_num`; khoá sự kiện: chuyển hàm tạo key flex vào `service.py`, inbox import ngược lại.
   - `_insights` dựng từ `src["issues"]` (hwError, instance), không lọc lại, không `next(...)`.
2. **Bytes kiểu nhị phân** (1024), giống `uiBytes` của trang và `backup/analysis`. Một helper `fmt_bytes` trong `flex/service.py` dùng cho Inbox, nhận định, PDF. Excel ghi số GB = bytes / 1024**3. Bỏ `GB = 10**9` / `_G` / `_bytes_text` 1e9 cũ. Sửa test theo số mới.
3. **Trạng thái nguồn:** `_source` dùng `source_status.state_of(last_ok, last_error, now, source_status.stale_after())` thay logic `err` tự viết. Giá trị `state` có thể là `stale`. Mức nguồn: `error` và `stale` → `warn`, giống hiện nay.
4. **Token trong thông báo lỗi:** thêm `flex.client.test(cfg) -> str`, chuyển nhánh test Flex của `sources.py` sang gọi hàm này. Trong `FlexClient`, mọi chuỗi lỗi ghi ra (`node["error"]`, notes, `FlexError`) đi qua một hàm che giá trị token (`***`). Thêm test: token xuất hiện trong exception giả không lọt vào `FlexNode.error` / note.
5. **JWT:** `token_expires_at` dùng `jose.jwt.get_unverified_claims(token).get("exp")`. Token không phải JWT thì trả None.
6. **Code chết:**
   - bỏ cột `FlexNode.state`, `FlexComponent.shelf_id` cùng chỗ parse / ghi của chúng;
   - bỏ `size` và `id` của volume, `currentState` của instance trong `parse_instance` nếu không ai đọc (grep cả `frontend/` để chắc);
   - `collector._ckey` → dùng `parse._key`;
   - `report_flex`: `esc(c["note"])`, bỏ import `CAPACITY_NOTE`;
   - `source_status`: lambda `keys` bỏ tham số `kind`;
   - `_measures` bỏ tham số `db`.
7. **Hiệu năng:**
   - `_nbu_pools`: không gọi `analysis.load_storage`. Đọc đúng lần sync pool mới nhất. Nếu `analysis` có helper cho nửa đầu thì dùng; không thì tách nửa đầu `load_storage` ra helper và để `load_storage` gọi nó.
   - `issue()`: dựng nguồn không có `_trend` / `_nbu_pools` (cờ `full=False`).
   - `_concurrent_jobs`: truy vấn `BackupJob` trực tiếp bằng SQL (nbu_key, end_time ≥ base_from, media server trong tập host — so theo tên ngắn: nạp các cột cần rồi lọc `short_name` nếu tên có domain), không qua `_load_jobs` / cache chung. Kiểm "đủ lịch sử" bằng `EXISTS` một job có `start_time <= base_from`. Giữ đúng tiêu chí leaf / category backup / failed như cũ. Nếu `_leaf_jobs` cần thì gọi trên tập đã lọc.
   - `diagnose_hw` / `nbu_links`: 3 truy vấn `IN (keys)` cho mọi nguồn, không lặp truy vấn theo nguồn.
   - `collector.store`: một SELECT component cho cả nguồn trước vòng lặp, một DELETE `node IN (...)`.
   - `credential_items`: giữ lọc hạn trong SQL như trước. `admin_dated` lấy bằng truy vấn nhỏ riêng cho kind flex.
8. Sau khi sửa, mọi test hiện có pass (sửa số trong test chỉ ở chỗ do mục 2 / 3 đổi).
## Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests/test_flex*.py tests/test_backup_diagnose*.py tests/test_report_center.py tests/test_config_backup*.py -q -p no:cacheprovider -W ignore` pass.
- [ ] Toàn bộ suite: `python -m pytest tests -q -p no:cacheprovider -W ignore --deselect "tests/test_pdf_fill.py::test_pdf_fill[backup-pdf]"`. Báo nguyên văn dòng tổng kết.
- [ ] `python -m pyflakes` sạch cho các file .py đã sửa.
## Bẫy
- Không chạy git stash / checkout / commit. Không in biến môi trường.
