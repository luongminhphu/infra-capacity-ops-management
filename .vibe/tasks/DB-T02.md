# DB-T02: Số đo giờ 45 ngày (có ngân sách), dọn Kho báo cáo hằng ngày, retention cảnh báo Sophos
## Mục tiêu
D2, D3, D4 trong `.vibe/PLAN.md`: hạ mặc định số đo gộp theo giờ 90 → 45 ngày (min 35), `purge_metrics` có ngân sách thời gian
+ `more`; `report_archive` vào lượt dọn hằng ngày; loại retention mới `ep_alert` 13 tháng.
## Bối cảnh cần biết
- Quyết định D2, D3, D4; challenge C-03, C-04, C-09 (`.vibe/CHALLENGES.md`). Chủ SP chọn 45 ngày (thẻ 20/12).
- DB-T01 đã thêm `snapshots_full` và helper xoá theo lô có ngân sách ở `collectors/retention.py` — đọc code hiện tại trước, dùng lại helper đó / `delete_chunked`, không viết bản mới.
- `ai_runs` đã được `ai_platform.alert_if_needed` dọn — KHÔNG đưa `ai_runs` vào `purge_all` (giữ `purge_simple` cho nút *Dọn ngay* nếu cần, nhưng tránh dọn hai nơi `report_archive`: sau thay đổi `report_archive` chỉ còn một đường dọn tự động + nút).
- Quy tắc CLAUDE.md: 4 (không đổi schema), 11, 12.
## Phạm vi
- Được sửa: `backend/app/config.py`, `backend/app/retention_policy.py`, `backend/app/collectors/retention.py`, `backend/app/metrics.py`,
  `k8s/01-configmap.yaml` / `.env.example` (chỉ nếu đang liệt kê `METRICS_HOURLY_DAYS`), test `backend/tests/test_retention*.py`, `backend/tests/test_metrics*.py` (nếu có).
- KHÔNG được sửa: models, database.py, frontend, endpoint/ ngoài việc import model.
## Yêu cầu chi tiết
1. `config.metrics_hourly_days` default 45; Spec `metrics_hourly` min 35 (max giữ). Override cũ trong `app_settings` < 35 sẽ bị `overrides()` bỏ qua → dùng mặc định: chấp nhận, ghi một dòng comment.
2. `metrics.purge_metrics(db, now, budget_s=..., pause_s=...)`: xoá theo lô có ngân sách thời gian chung cho cả 3 tầng; trả thêm `more` = 1 khi hết ngân sách còn dòng. Dùng chung cơ chế ngân sách với `collectors/retention.py` (đưa phần dùng chung vào `delete_chunked` với tham số `deadline` tuỳ chọn nếu gọn nhất). `run_now` (nút) vẫn dọn hết: cho phép ngân sách None = không giới hạn.
   `maybe_rollup` không đổi lịch; khi `more` thì lượt rollup sau (≥ 55 phút) dọn tiếp — đủ.
3. `purge_all`: thêm dọn `report_archive` theo `values(db)["report_archive"]` (dùng `report_archive.delete_where` như `purge_simple`) và `ep_alert` mới. `purge_simple` chỉ còn `ai_runs` (cho nút) hoặc bỏ hẳn nếu `run_now` đã gọi `purge_all` — tránh code chết / dọn trùng.
4. Spec `ep_alert`: nhãn "Cảnh báo Sophos Central", nhóm GROUPS[2] ("Sự kiện & đối soát"), "tháng", default lambda: 13, min 1, max 120, targets `EpAlert.raised_at`, job "retention", counter "ep_alert"; hàm purge tương tự `purge_hw_alerts` (dùng chung một hàm theo model + cột thay vì chép).
5. Test số cụ thể:
   - `purge_metrics` với hourly 45: điểm giờ 44 ngày còn, 46 ngày xoá; ngân sách 0 → `more == 1` và còn dòng; ngân sách None xoá hết.
   - `_tier` (metrics) cửa sổ 30 ngày, hourly 45 ngày, chuỗi mỗi giờ có lỗ 3 giờ đúng 30 ngày trước → `hour`.
   - `purge_all` xoá `report_archive` 401 ngày (giữ 399) và `ep_alert` 14 tháng (giữ 12) với mặc định.
   - `validate({"metrics_hourly": 34})` lỗi, 35 hợp lệ.
## Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests -q -k "retention or metrics or archive or endpoint"` pass (dán output)
- [ ] `python -m pyflakes` các file đã sửa sạch
## Ghi chú
- Comment code tiếng Anh, nhãn tiếng Việt có dấu. Không commit.
