# N0a-1b: sửa Gate 2 của N0a-1 (try-log)

## Mục tiêu
Sửa các finding Gate 2 của N0a-1 ở `.vibe/CHALLENGES.md`, mục "Gate 2 N0a-1": G2-F1 đến G2-F6 và Q2. Hành vi khác giữ nguyên.

## Phạm vi
- Được sửa: `backend/app/backup/client.py` (chỉ `parse_try_log`, `fetch_try_logs`), `backend/app/backup/collector.py` (chỉ phần try-log: `pick_try_log_jobs`, `_try_log_fetcher`, `_sync_try_logs`, khối gọi trong `_sync_netbackup_locked`), `backend/tests/test_backup_trylog.py`.
- KHÔNG sửa: `analysis.py`, `service.py`, `diagnose.py` (task khác đang sửa).

## Yêu cầu
1. **F1, theo cụm.** `pick_try_log_jobs(jobs, have, limit)`: cụm (status, storageUnit) nào có job thuộc `have` thì bỏ cả cụm.
   - Sửa test cũ "700 đã có log → chọn 40" cho đúng hành vi mới.
   - Thêm test: sync demo hai lần thì số dòng `backup_try_log` không tăng ở lần hai, với cùng job và cùng `now`.
2. **F2, ghi an toàn.**
   - `parse_try_log` nhận thêm tham số `index`. `tryNo` = `tryNumber` nếu là số nguyên ≥ 1, ngược lại `index + 1`. `fetch_try_logs` truyền `enumerate`.
   - Trong collector, khử trùng `tryNo` trong mỗi job.
   - `media_server` / `storage_unit` = `str(x)[:255]` hoặc None. `message` đã cắt sẵn.
   - Insert từng job trong `db.begin_nested()` (savepoint). Mẫu: `_insert_new_jobs` trong collector, đọc trước. Job hỏng thì rollback savepoint đó, `logger.warning("NetBackup %s: try-log of job %s not stored (%s)", key, job_id, type(exc).__name__)` rồi bỏ qua job đó.
   - Khối gọi `_sync_try_logs` trong `_sync_netbackup_locked`: thay `logger.exception` bằng `logger.warning(..., type(exc).__name__)`, không `exc_info`. Lý do: tham số SQL có nội dung try-log.
3. **F3, phong bì.**
   - `fetch_try_logs`: `data` là dict thì bọc thành `[data]`; không phải list hay dict thì raise `NetBackupError("Phản hồi try-log không đúng dạng")`. Không ghi marker.
   - Chỉ ghi marker `try_no=0` khi `data` là list rỗng thật.
   - Cuối lượt `logger.info` số job rỗng nếu > 0; chỉ ghi số đếm.
4. **F4, thời gian.**
   - Dừng lô sau 2 lỗi `NetBackupError` liên tiếp có `status is None` (lỗi mạng hoặc timeout).
   - Ngân sách 120 giây cho cả bước, dùng `time.monotonic()`; hết thì dừng.
5. **F5, truy vấn.**
   - Một truy vấn lấy `job_id, parent_job_id, status, category, storage_unit, media_server, end_time`, lọc `nbu_key == key`, `start_time >= now - 8 ngày`, `end_time >= now - 48 giờ`.
   - Gọi `_leaf_jobs` trên toàn bộ 48 giờ, sau đó mới lọc `endTime >= now - 24 giờ`. Có thể đưa tham số `since` vào `pick_try_log_jobs`.
   - Bỏ truy vấn `media` thứ hai.
6. **F6, cắt dòng.** Khi vượt 8 KB, bỏ dòng INFO cũ nhất trước. Hết INFO mới bỏ WARNING+ cũ nhất. Vẫn chèn "…" khi có cắt.
   - Test: 300 WARNING, 1 ERROR ở đầu và 20 INFO cuối, tất cả vượt 8 KB. Sau khi cắt, dòng ERROR vẫn còn.
7. **Q2.** Chỉ dừng lô với cảnh báo `TRY_LOG_DENIED` khi **hai** job đầu đều lỗi 403 / 404, hoặc chỉ có một job và job đó lỗi 403 / 404. Một 404 lẻ thì bỏ qua job đó và đi tiếp.
   - Test: 404 ở job đầu, job hai OK → không có warning, job hai được lưu.
   - Test: `tryNumber` thiếu ở 2 try → `try_no` 1 và 2, lưu đủ.

## Tiêu chí
- [ ] `cd backend && python -m pytest tests/test_backup_trylog.py tests/test_backup.py -q` pass.
- [ ] `python -m pyflakes app/backup/client.py app/backup/collector.py tests/test_backup_trylog.py` sạch.

## Bẫy
- Không git stash / checkout / commit; không in biến môi trường.
- Một task khác đang sửa `analysis.py` (thêm `storageUnit` / `mediaServer` vào `_job_dict`). Không đụng file đó.
