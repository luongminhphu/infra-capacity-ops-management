# CF-C5: Sửa Gate 2 PR-C1 (C-38..C-44)
## Mục tiêu
Sửa 7 điểm Fable nêu ở Gate 2 PR-C1, giữ nguyên các hành vi khác.
## Bối cảnh
- Quy tắc CLAUDE.md: 7 (owner scope), 11 (test có số liệu), 12 (không gọi lặp). Skill: web-layout.
- Diff PR-C1: `git diff 316eab2..HEAD -- backend frontend`.
## Phạm vi
- Được sửa: backend/app/healthscore/service.py, backend/app/owners/profile.py, backend/tests/test_health_score.py, backend/tests/test_owner_access.py, frontend/js/views/executive.js, frontend/js/views/entity.js, frontend/js/views/health_score.js (chỉ hsIntoEntity trả x), frontend/js/views/owner_portal.js, frontend/js/views/payments.js.
- KHÔNG sửa: file khác, schema, API route mới.
## Yêu cầu
1. C-38 `_outside`: chỉ bỏ sự kiện khi `ci_id in counted` VÀ `source in calc.SOURCE_COMPONENT`. `counted` chỉ gồm CI cluster + CI của hệ thống `active` (không lấy SystemMember của hệ thống không active). Test: sự kiện `endpoint` crit trên VM thuộc cluster → có trong `outside`; sự kiện nguồn có trong SOURCE_COMPONENT trên CI cluster → không.
2. C-41 `_outside` lọc nguồn của module đang ẩn, cùng cách các chỗ đọc khác (`routers/cmdb.py` / `events/service.py` `_hidden_sources` hoặc tương đương — dùng helper sẵn có). Test một ca nếu helper có thể monkeypatch đơn giản.
3. C-39 `owners/profile.py`: trong `build` và `overview`, sự cố chỉ tính khi `OpsIncident.ci_id IN related` (bỏ nhánh `root_ci_id`). Test: sự cố có ci_id = VM của owner B, root_ci_id = host chung với VM của owner A → owner A không thấy (overview incidents, incidentSystems, profile incidents).
4. C-40 executive.js `execScoreVerdict`: bỏ khối "nguồn mất kết nối" khi `d && d.ownerScope`; mức nguồn lấy từ `item.level` của `/sources/status` (error → crit), worst của các item lỗi; nhãn "điểm sức khoẻ" trong label chỉ khi `d` có clusters/systems; khi `hsState.error` vẫn giữ ghi chú "Chưa tải được điểm sức khoẻ." (kể cả khi bad do mảng khác). Label khi không có điểm nhưng có mảng khác: "Kết luận chung (capacity + hạ tầng khác)".
5. C-42 entity.js: `hsIntoEntity` trả `x` (hoặc null khi lỗi); thẻ CI cluster dùng lại kết quả đó thay vì gọi `/health-score/entity` lần hai. `enVerdictAdd` bỏ qua khi `d` không còn là thẻ đang hiển thị (lưu `d` hiện tại trên mount, so đúng object).
6. C-43: phần sự kiện mức ok không tự tạo dải kết luận khi không có phần thật nào khác (thẻ không có phần nào → không pill). owner_portal `opSystemVerdict`: hệ thống 0 VM → `uiNote('Hệ thống chưa có VM nào được gán.')` thay verdict.
7. C-44 payments.js: `const g = d.global || { open: 0, overdue: 0, missingDocs: 0, openTotal: d.openTotal || 0 }`.
## Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests/test_health_score.py tests/test_owner_access.py tests/test_cmdb_impact.py tests/test_api_r2_pr12.py -q` pass
- [ ] `python -m pyflakes` sạch cho file .py đã sửa; `node --check` cho file .js đã sửa
## Bẫy
- Demo :8765 đang chạy backend PR-C1 (không tự khởi động lại; nếu cần trình duyệt dùng port khác rồi tắt).
- Không đổi mã đối soát, không đổi quyền route.
