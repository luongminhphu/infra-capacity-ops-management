> Bước HM **chưa** có uỷ quyền merge: PR chờ chủ SP duyệt.

# PLAN HM — Trang chủ bớt đỏ, Inbox và Sự cố dùng chung một cách đếm (21/12, /impeccable critique P1)
Nguồn: `/mnt/project-files/critique/2026-12-21-giao-dien-ico.md` (P1). Chủ SP 21/12: "Làm tiếp phần Giao diện".
## Mục tiêu
Mở Trang chủ là biết làm việc nào trước (không chỉ "38 vượt ngưỡng"); một việc đã có người nhận ở Sự cố thì Inbox cũng thấy là đã có người, và hai trang dùng cùng một chữ "chưa ai nhận".
## Hiện trạng (DEMO 21/12)
- Kết luận: "120 việc mới hoặc nặng hơn trong 24 giờ qua: 38 vượt ngưỡng, nhiều nhất ở Backup." — chỉ đếm, không nêu việc nào trước. 38 dòng ⊗ đỏ liền nhau.
- Inbox tab "Chưa giao 120" chỉ xét người giao trong Inbox; Sự cố "62 chưa ai nhận" xét người nhận sự cố. 114 / 120 việc có sự cố gắn. Nhận sự cố ở trang Sự cố → Inbox vẫn "Chưa giao".
- Dòng Inbox không cho biết sự cố đã có người nhận (chỉ thấy trong khung chi tiết).
- Rail "Vận hành 77" = Capacity + Sức khoẻ + Backup; Sự cố 62 đếm riêng, không giải thích.
## Ngoài phạm vi
Schema; endpoint mới; đồng bộ hai chiều người giao Inbox ↔ người nhận sự cố; xếp theo số hệ thống bị ảnh hưởng (cần backend); đổi mức của mục; P3 (chữ Trang chủ, PR riêng); P2 segmented control.
## Quyết định
- D1 Một hàm `homeHandler(i)` (sau Gate 1 F1/F6): người xử lý = người giao trong Inbox; nếu không có thì sự cố gắn **chưa đóng** và `status==='acked'` (cùng nghĩa "đã nhận" với trang Sự cố và badge) → tên người nhận; sự cố chỉ được giao (`assignee`) mà chưa Nhận vẫn tính chưa ai nhận, chỉ hiện tên người được giao. `mine` = người giao Inbox hoặc người được giao sự cố là tôi (F5).
- D1b Backend nhỏ `routers/home.py::get_inbox` (F2/F3): `incident` thêm `ackedBy`, `assigneeName` (`events.service._assignee_names`, một truy vấn); dòng gộp dò sự cố qua `members`, chọn sự cố "ít được xử lý nhất" (open > acked > resolved) + `count`.
- D2 Tab "Chưa giao" đổi thành "Chưa ai nhận" (cùng chữ với Sự cố); đếm + lọc theo D1.
- D3 Trong mỗi nhóm mức: việc chưa ai nhận lên trước, việc đã có người xuống sau (giữ thứ tự cũ trong mỗi phần). Cột phải của dòng hiện tên người xử lý theo D1.
- D4 Kết luận (F4): câu chính nêu nơi tập trung có số + số chưa ai nhận ở mức cao nhất; "Làm trước" ≤ 3 việc mức cao nhất chưa ai nhận trên toàn bộ việc mở (không theo bộ lọc), xếp mới 24 giờ → có hạn gần → thứ tự server, tối đa một việc mỗi nguồn trước khi lấy thêm; không dùng `objects`. Bấm: xoá lọc mức / miền / tab nếu dòng bị ẩn, mở "Xem thêm", chọn dòng.
- D5 Tooltip badge: rail "N việc trong Inbox; sự cố đếm riêng ở Sự cố & thay đổi"; Sự cố "N sự cố chưa ai nhận (gom các việc Inbox theo đối tượng)".
- D6 Không thêm màu / token; glyph + nhãn mức giữ nguyên (MASTER).
## Tiêu chí hoàn thành
- [ ] DEMO: nhận một sự cố ở trang Sự cố → Inbox tab "Chưa ai nhận" giảm, dòng hiện tên người nhận và xuống cuối nhóm (F7: trang Sự cố xoá bản sao Inbox sau thao tác).
- [ ] Kết luận Trang chủ có "Làm trước" ≤ 3 việc, bấm chọn đúng dòng; 390 px không cuộn ngang.
- [ ] ui_audit 1440 + 390 không lỗi mới; không lỗi console.
- [ ] `python -m pytest tests -q` (gồm test_frontend_api_usage), `/simplify`, `/security-review`.
## Task
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| HM-1 | D1–D5 ở `home.js`, D1b `routers/home.py`, F7 `incidents.js`, CSS cuối `modules.css`, docs | Thấp | done |
## Hoãn
- "Giao cho tôi" với dòng gộp chỉ xét sự cố đại diện (C-13); làm khi có người dùng phản ánh, cần backend trả assignee mọi member.
