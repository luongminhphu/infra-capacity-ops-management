# LOG
- 21/12 HM plan từ critique P1; đo DEMO: 120 việc mở (38 crit, 34 Backup), 114 có sự cố, 62 sự cố chưa ai nhận, rail Vận hành 77.
- 21/12 HM-1 tự làm (home.js, home.py, incidents.js, CSS, docs); DEMO: nhận sự cố #3 → Chưa ai nhận 120→116; ui_audit home+incidents 1440/390 sáng+tối sạch.
- 21/12 Gate 2 PASS WITH CONCERNS: C-09…C-12 sửa, C-13 hoãn. /simplify (4 agent): sửa sort ổn định, chọn Làm trước dễ đọc, homeHandler gọn, `homeInboxInvalidate()` dùng chung 3 chỗ (bỏ qua `ticket`), bỏ scroll thừa, dùng INC_STATUS, một fallback tên. Bỏ qua (ghi PR): tính "người xử lý" ở server (`handler` trên item), service public thay `_assignee_names`, `homeMine` tách khỏi `homeHandler` (cố ý: việc được giao sự cố mà chưa Nhận nằm ở cả Giao cho tôi và Chưa ai nhận).
