# TL-10c: Backend listing — hiệu năng + test owner scope
## Bối cảnh: CHALLENGES "TL" G2-F5, G2-F10, dòng /simplify. Quy tắc 8, 11, 12.
## Phạm vi: `backend/app/events/changes.py`, `backend/tests/test_change_failure.py`. Không frontend.
## Yêu cầu
1. `_timeline`: khi không `truncated` dùng lại `rows` đã có (`(r.at, r.kind, r.id)`), chỉ chạy truy vấn 3 cột khi bị cắt.
2. `LANE_OF = {k: LANES.index(v) for k, v in KIND_GROUP.items()}` cấp module; bỏ fallback "HA / alarm" không tới được (kind lạ → bỏ qua hoặc làn cuối, có comment một dòng). Bucket ngày dùng `timeutil.vn_day_start` (nếu có — kiểm) thay `vn_to_utc(to_vn_date(at))`.
3. `scope_ci_ids` chỉ tính một lần mỗi request: `_period` / `_marked` nhận `ids` đã tính (tham số tuỳ chọn, giữ tương thích `failure_stats`).
4. Test: thêm assert với owner scope giới hạn một hệ thống → `followed.actions` và tổng `n` timeline chỉ gồm thay đổi trong phạm vi (dùng fixture / cách tạo hệ thống sẵn có trong tests — grep `OwnerScope` / `osc` trong tests).
## Tiêu chí
- [ ] `cd backend && .venv/bin/python -m pytest tests/test_change_log.py tests/test_change_failure.py tests/test_kpi*.py -q` pass; `pyflakes app/events/changes.py`.
