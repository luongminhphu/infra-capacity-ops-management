# CF-A3: Mô phỏng sự cố tính mức cho VM chưa có owner + tiêu đề khuyến nghị Dự phóng có vCenter
## Bối cảnh
- PLAN D4, D6; CHALLENGES C-7, C-9. Quy tắc 5, 11, 12. Skill `capacity-math` (planning).
## Phạm vi
- Được sửa: backend/app/outage/calc.py, frontend/js/views/outage.js (chỉ nếu cần hiển thị "(mặc định mức 3)"), backend/app/report_outage.py (chỉ nếu cần cùng ghi chú), backend/app/planning.py, backend/tests/test_outage_calc.py, backend/tests/test_planning*.py (file test planning hiện có).
- KHÔNG: capacity.py, core.js, schema.
## Yêu cầu
1. outage/calc.py ~478-509: bỏ điều kiện `if sid is not None` để nhóm "Chưa có owner" cũng có level / reasons / overRto theo RTO / RPO của mức 3 (đã có `crit = criticality or 3`). Lý do ghi "(mặc định mức 3)" cho nhóm này. Kiểm `systemLevels` (~515) và test đếm mức. Headline (outage.js `outHeadline`) đếm `overRto` → nhóm này được tính tự nhiên; `outLevel` không còn bỏ qua nhóm.
2. planning.py:350 tiêu đề khuyến nghị dùng `c["label"]` nếu label đã phân biệt vCenter khi trùng tên (kiểm nơi dựng label); nếu label không có vCenter thì thêm " · <vCenter>" chỉ khi tên trùng giữa các vCenter.
3. Test số cụ thể: nhóm chưa có owner ngừng 72 giờ, RTO mặc định mức 3 = 24 giờ → level ≠ None (VƯỢT NGƯỠNG/crit theo _band), overRto True; hai cluster cùng tên ở vc1 / vc2 → hai tiêu đề khác nhau.
## Tiêu chí hoàn thành
- [ ] `python -m pytest tests -q -m "not slow" -p no:warnings -k "outage or planning"` pass; pyflakes sạch.
