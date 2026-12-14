# R2-S: sửa các điểm /simplify của R2 (hành vi giữ nguyên trừ chỗ ghi rõ)

## Bối cảnh
Thay đổi đang chờ của R2 (git diff HEAD + file mới `backend/app/dsfiles/`, `backend/app/vcenter/dsfiles.py`, `backend/tests/test_dsfiles_*.py`).
Quy tắc CLAUDE.md 1, 4, 8, 12. Không đổi hành vi ngoài các mục ghi "đổi hành vi". Không đổi schema ngoài mục ghi rõ.

## Việc cần làm
1. `backing_key` + `EMPTY_DS_TYPES` chuyển từ `showback/reclaim.py` sang `shared/identity.py` (tên `datastore_backing_key`, `SCANNABLE_DS_TYPES`
   hoặc giữ tên — chọn một, cập nhật mọi chỗ gọi); `dsfiles/service.py` không import `showback` nữa; `reclaim.report` import
   `dsfiles.service` ở đầu file nếu hết vòng import.
2. `reclaim.py`: `FILE_KINDS` lấy từ `dsfiles.models.KINDS` (không chép tuple). `byKind[k]` thêm `object` ("datastore" / "file") cho loại không gắn
   tiền (cả `empty_datastore`, cùng `sizeGb` cho loại file); `showback.js` KPI: một nhánh theo `k.object` (bỏ so `key === 'empty_datastore'` và
   `sizeGb === undefined`), thẻ "File mồ côi" gộp vẫn giữ.
3. `showback.js`: giữ giới hạn 1000 dòng cả khi lọc theo loại (đổi hành vi — Excel đã có đủ dòng).
4. vcaccess: `ico["allowed"]` (list) → `ico["dsScan"]` (bool); `ico_excess(ico, rows)`: quyền ngoài chỉ-đọc được bỏ khi `ico.get("dsScan") and p in SCAN_RIGHTS`;
   dòng role bỏ khi `ico.get("dsScan") and r.get("browseOnly")`. `ico_allowed` giữ (dùng để tính `browseOnly`). Service trả thêm `icoAllowedText`
   (các quyền được phép đang có, vd "Datastore.Browse (quét datastore)") và `icoExtraText` chỉ là quyền thừa thật; `vcaccess/text.py` +
   `frontend/js/views/vcaccess.js` in `icoAllowedText` nguyên văn thay cho chữ "(quét datastore)" viết cứng. Sửa test vcaccess cho khớp.
5. `dsfiles/service.py`:
   - `scan_round`: gộp các nhánh except — `(DsScanTimeout, DsScanNoPermission)` một nhánh (status / note tính theo loại, `_rest` trước `_fail`,
     một commit), `DsScanError` một nhánh, `Exception` một nhánh (log + note chung).
   - `rows`: lọc bằng JOIN `ds_scan_state` (status `ok`, `verified_at >= now - SHOW_HOURS`) trong SQL; bỏ nhánh `if s else` chết.
   - `status`: so trực tiếp `whole.scanned_at > now - REST_HOURS` (hoặc `_resting` nhận dòng), một vòng qua danh sách.
   - `_state`: bỏ tham số `name` (người gọi tự gán `ds_name`).
   - `pick`: dùng dòng có sẵn trong `states` thay vì `_state()` truy vấn lại; tính `backing_key` một lần mỗi datastore.
   - `prune`: lấy xong `ds_key` / trạng thái thì `db.commit()` (nhả kết nối) TRƯỚC khi gọi `client.read_used`, rồi mới ghi.
   - `_naive` → `timeutil.parse_iso_utc` nếu nó nhận datetime và trả UTC naive (đọc `timeutil.py` để chắc), ngược lại giữ.
6. `dsfiles/rules.py::is_used`: tách phần dựng tập (`used` keys, `vmxDirs` keys, group keys) thành một hàm `used_index(used, vmx_dirs)` gọi một lần
   mỗi datastore trong `prune`; `is_used(path, kind, index)`. Sửa test.
7. `vcenter/dsfiles.py`: bỏ regex `_PATH`, dùng `dsfiles.rules.split_path` (None → coi như không tách được, vẫn `blocked` như cũ);
   trong `_read_vms` tính `sorted(paths)` / `vmxDirs` một lần ngoài vòng theo datastore.
8. `vcenter/demo_generator.py`: một helper tên→khoá `datastore-{1000+i}` dùng chung cho `collect_extras` và `_demo_ds_vms`; `collect_files` không
   dựng inventory demo hai lần (truyền kết quả vào phần dùng chung với `demo_used`).
9. Scheduler (đổi hành vi): `dsscan` không được chặn vòng poll — chạy `jobruns.timed("dsscan", …)` trong một task nền (`asyncio.create_task(asyncio.to_thread(...))`),
   chỉ khởi động khi task trước đã xong (biến module giữ task); lỗi được log (callback / try trong hàm bọc). Giữ `_beat`.

## Tiêu chí hoàn thành
- [ ] `/tmp/claude-0/venv/bin/python -m pytest tests/test_dsfiles_service.py tests/test_dsfiles_client.py tests/test_dsfiles_rules.py tests/test_reclaim_kpi.py tests/test_vcaccess_api.py tests/test_vcaccess_rules.py tests/test_vcaccess_reports.py tests/test_sources.py tests/test_report_center.py tests/test_frontend_api_usage.py -q` pass
- [ ] pyflakes các file .py đã sửa sạch (trừ cảnh báo fixture cũ)
- [ ] `node --check frontend/js/views/showback.js frontend/js/views/vcaccess.js`
- [ ] grep: không còn `from ..showback` trong `dsfiles/`; không còn `_PATH` trong `vcenter/dsfiles.py`

## Ghi chú
Không chạy cả bộ test. Không commit. Mục nào làm thấy đổi hành vi ngoài ý / phải sửa xa ngoài diff thì bỏ và ghi lý do trong báo cáo.
