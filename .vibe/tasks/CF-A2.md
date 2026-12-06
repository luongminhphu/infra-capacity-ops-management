# CF-A2: RPO của client backup theo mức quan trọng (một thước với tab DR)
## Mục tiêu
Tab Client & RPO và tab Khôi phục & DR dùng cùng RPO mục tiêu cho VM thuộc hệ thống; mọi chữ / số / file xuất nói đúng quy tắc mới.
## Bối cảnh
- PLAN: .vibe/PLAN-critique-fix2.md D3; CHALLENGES-critique-fix2.md C-1, C-2, C-3 (đọc kỹ).
- Quy tắc CLAUDE.md 2 (demo), 5 (tiếng Việt), 9 (IP), 10, 11 (test có số), 12. Skill: `netbackup-api`.
## Phạm vi
- Được sửa: backend/app/backup/analysis.py, backend/app/dr/service.py (client_rpo), backend/app/backup/service.py (chỗ gọi), backend/app/report_backup.py, backend/app/excel_backup.py, backend/app/services/entities.py (whitelist trường client), frontend/js/views/backup.js (panel-sub Client & RPO + khối chi tiết client), backend/tests/test_backup.py, backend/tests/test_dr.py.
- KHÔNG: dr/rules.py, inbox.py, ops_alerts, capacity.py, core.js, schema.
## Yêu cầu
1. `dr.service.client_rpo` trả `{client_key: (hours, criticality)}` — khi client thuộc nhiều hệ thống chọn cặp của hệ thống có mức quan trọng cao nhất (số mức nhỏ nhất), giờ = RPO của mức đó (giả định A1: không suy mức từ giờ). Cập nhật mọi chỗ gọi.
2. `analysis.py` (~331): client có trong client_rpo → `rpo` = RPO theo mức (KHÔNG min với lịch), `rpoSource = "criticality"`; không có → như cũ: lịch (`schedule`) rồi ngưỡng chung (`global`). `rpo_crit = rpo + max(0, rpo_crit_hours − rpo_hours)` cho mọi trường hợp (C-1: không crit tức thì). Dòng client thêm `rpoSource`, `criticality` (None khi không thuộc hệ thống). Note "Quá RPO" ghi "(RPO X giờ theo mức N)" / "theo lịch" / "ngưỡng chung".
3. Chữ: tiêu đề finding (~453) không còn gắn `th.rpo_hours` cố định — "N client quá RPO mục tiêu"; câu tóm tắt (~735) "client đạt RPO mục tiêu"; report_backup.py:209 và :898-902 mô tả: VM thuộc hệ thống dùng RPO theo mức quan trọng, client khác dùng RPO theo lịch rồi ngưỡng chung; nghiêm trọng khi quá RPO thêm N giờ (N = rpo_crit − rpo).
4. Excel backup (:80, :211) thêm cột "RPO mục tiêu (giờ)" + "Nguồn RPO" (Theo mức N / Theo lịch / Ngưỡng chung) nếu chưa có cột RPO; entities.py:481 thêm `rpoSource`, `criticality` vào whitelist.
5. backup.js:309 panel-sub: "RPO mục tiêu: VM thuộc hệ thống theo mức quan trọng (Cài đặt → Ngưỡng backup), client khác theo lịch backup hoặc ngưỡng chung X giờ. Nghiêm trọng khi quá RPO thêm Y giờ hoặc lỗi liên tiếp từ Z lần. Tab DR đo theo bản khôi phục được trong catalog." Khối chi tiết client hiện "RPO mục tiêu X giờ · theo mức N" (nguồn tương ứng). Escape mọi chuỗi.
6. Test số cụ thể: client mức 1 (RPO 24) 30 giờ → warn "Quá RPO", rpoSource criticality, rpoHours 24; 80 giờ → crit (24 + 46 = 70); client mức 3 (48) lịch hằng đêm 40 giờ → ok (không còn min 33); client không hệ thống lịch đêm 40 giờ → warn rpo 33 (như cũ); client thuộc 2 hệ thống mức 1 và 3 → (24, 1). Sửa test_dr.py:124-125 theo kiểu trả về mới; test_dr.py:38 phải vẫn đúng.
## Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests -q -m "not slow" -p no:warnings -k "backup or dr or entities or report"` pass, rồi chạy cả bộ `-m "not slow"`.
- [ ] `python -m pyflakes` các file .py đã sửa sạch.
## Bẫy
- alertKey của finding đổi theo tiêu đề → sự kiện cũ đóng / mới mở một lần: chấp nhận, không thêm logic giữ khoá.
- Demo generator không cần trường mới (dữ liệu từ hệ thống demo).
