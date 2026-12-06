# CF-A6: sửa sau Gate 2 PR-A
## Bối cảnh
CHALLENGES-critique-fix2.md C-10..C-16 (Gate 2). Quy tắc 5, 6, 11, 12. Skill `web-layout`, `capacity-math` (licensing).
## Phạm vi
- Được sửa: frontend/js/views/executive.js, health_score.js, backup.js, licensing_assess.js, entity.js, outage.js; backend/app/report_license.py, report_backup.py, report_outage.py; test hiện có (test_asset_summary.py / test_license*.py, test_outage*.py) nếu thêm test.
- KHÔNG: licensing/assess.py logic tính, schema, capacity.py, core.js.
## Yêu cầu
1. C-10 executive.js `execScoreVerdict`: ngoài cluster (lọc vCenter), xét thêm `hsState.data.systems` (điểm theo hệ thống; nếu đang lọc vCenter thì chỉ hệ thống có VM ở vCenter đó nếu dữ liệu có trường để biết — nếu không có trường thì chỉ xét hệ thống khi không lọc vCenter). Headline nêu đối tượng xấu nhất (cluster hoặc hệ thống). Nhãn "Kết luận chung (capacity + điểm sức khoẻ)".
2. F2: nhãn "Kết luận chung" khi đã có dữ liệu điểm cho phạm vi (kể cả không xấu hơn capacity); "Kết luận capacity" chỉ khi chưa tải / lỗi / không có cluster nào trong phạm vi.
3. F5: chỉ coi điểm "kéo xuống" khi mức ∈ warn / bad / crit; khi /health-score lỗi (`hsState.error`) thì không dùng `hsState.data` cũ (ghi "Chưa tải được điểm sức khoẻ").
4. F3 backup.js:185 sub KPI "… client · RPO mục tiêu" (bỏ số ngưỡng chung).
5. A3: backup.js panel-sub và report_backup.py chữ biên crit dùng `Math.max(0, …)` / `max(0, …)`.
6. F4: khi status `no_entitlement`, dòng "Chi phí bù thiếu hụt" (web licensing_assess.js, PDF report_license.py) hiện "chưa so" và KHÔNG cộng vào tổng chi phí (`_summary_box` total). Test số cụ thể nếu chạm tính tổng ở report_license (vd tổng không gồm dòng no_entitlement).
7. F6 entity.js: `enTabs` chỉ nhận `tab` thuộc `EN_TABS` (khác → bỏ qua); `fail()` của `enTimeline` xoá `mount.dataset.wantTab` trước khi `enTabs(mount)` để URL bỏ `tab`.
8. F7: chỗ đếm "N hệ thống vượt RTO" ở outage.js (~101) và report_outage.py (~53): nếu nhóm "Chưa có owner" vượt thì ghi "N hệ thống vượt RTO (gồm VM chưa có owner)" hoặc tách "N hệ thống + VM chưa có owner"; giữ ngắn.
## Tiêu chí hoàn thành
- [ ] `node --check` các JS; `python -m pytest tests -q -m "not slow" -p no:warnings -k "licens or summary or outage or backup"` pass; pyflakes sạch.
