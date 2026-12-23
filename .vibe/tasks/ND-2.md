# ND-2: Cửa sổ bảo trì lặp lại
## Bối cảnh cần biết
- Đọc `.vibe/PLAN.md` (mục *Sau Gate 1* đè lên quyết định phía trên) và CLAUDE.md quy tắc 5, 7, 12, 13. UI tiếng Việt có dấu; code, comment tiếng Anh. Thay đổi nhỏ nhất, dùng helper có sẵn.
- Các coder khác đang sửa file khác cùng cây làm việc: chỉ đụng file trong *Phạm vi*, không `git add / commit / stash / checkout`. Không sinh lại `api_client.js`, không sửa docs / CLAUDE.md.
- Test: `cd backend && /tmp/venv/bin/python -m pytest <file> -q -p no:cacheprovider`; không chạy cả bộ. pyflakes: `/tmp/venv/bin/python -m pyflakes <file>`.
- Căn hàng ô nhập theo skill `web-layout` (chủ sản phẩm từng phàn nàn ô bị lệch).
## Phạm vi
- Được sửa: `backend/app/events/models.py`, `backend/app/database.py` (dict additive), `backend/app/events/sla.py`, `backend/app/routers/sla.py`, `backend/app/config_backup/relink.py`, `backend/app/timeutil.py` + `backend/app/spend/fiscal.py` (nếu chuyển `add_months`), `frontend/js/views/sla.js`, `frontend/css/modules.css` (khối `.mw-*` / cuối file), test mới `backend/tests/test_maintenance_series.py`, `test_config_backup_relink.py`.
## Yêu cầu
1. Cột `maint_window.series_id` String(36) nullable; additive; relink chép cột này.
2. `POST /api/maintenance` thêm `repeat` (`weekly` | `monthly`), `until` (YYYY-MM-DD ngày VN, gồm cả ngày đó), `dryRun` (bool). Không có `repeat` → hành vi cũ nguyên vẹn (`save_window` giữ hợp đồng: rollout dùng `w.id`). Có `repeat`: 2 ≤ số lần ≤ 60; lần cuối ≤ 364 ngày từ bây giờ; mỗi lần ≤ 24 giờ; lần đầu không ở quá khứ; `all` + lặp cần admin (403). Hàng tháng tính trên lịch VN từ lần ĐẦU (`add_months(first, i)`, 31 → cuối tháng), giữ giờ VN và thời lượng; hàng tuần +7 ngày.
   Kiểm hết rồi mới ghi; một commit; một audit `maintenance.create` có `seriesId`, `count`. `dryRun` trả `{count, occurrences:[{startsAt, endsAt}]}` không ghi, cùng kiểm tra. Ghi trả thêm `seriesId`, `count`.
3. `DELETE /api/maintenance/{id}?series=1`: dòng không có `series_id` → 422 không xoá gì; có → xoá mọi dòng cùng chuỗi `starts_at` > bây giờ, giữ dòng đang / đã qua; một audit có `seriesId`, `count`; trả `count`. Không `series` → như cũ.
4. `window_out` trả `seriesId`. Mọi nơi đọc khác không đổi.
5. `sla.js`: form thêm ô *Lặp lại* (Không lặp / Hàng tuần / Hàng tháng) và *Đến ngày* (`input[data-date]`, chỉ hiện khi lặp). Có lặp: bấm Lưu → dryRun → hộp xác nhận nêu số lần, lần đầu, lần cuối, và khi phạm vi Tất cả thì câu cảnh báo tắt mọi cảnh báo ở mỗi lần → ghi. Bảng: mỗi chuỗi một dòng (lần đang / kế tiếp, "còn N lần, đến dd/mm/yyyy"), mở ra thấy từng lần; nút *Xoá các lần sắp tới* và xoá từng lần. Khoá nút khi đang gửi. Lịch ±30 ngày giữ nguyên. Chuỗi API: thêm tham số bằng `api.*` `{query, body}`.
## Tiêu chí hoàn thành
- [ ] test: tuần (số lần, giờ), tháng ngày 31 và 01:00 VN ngày 1 (UTC là ngày trước), `until` gồm cả ngày cuối, quá 364 ngày, > 60 lần, < 2 lần, > 24 giờ, quá khứ, `all` với owner admin 403, dữ liệu sai không ghi gì, dryRun không ghi, xoá chuỗi giữ dòng đã qua + cửa sổ lẻ + chuỗi khác, 422 dòng lẻ, tắt cảnh báo ở lần giữa chuỗi, relink giữ `series_id`, schema additive trên bảng cũ
- [ ] `tests/test_sla.py tests/test_rollout_api.py tests/test_prechange*.py tests/test_config_backup_*.py tests/test_frontend_*.py tests/test_api_catalog.py` pass (nếu test catalog đòi sinh lại client thì ghi vào báo cáo)
