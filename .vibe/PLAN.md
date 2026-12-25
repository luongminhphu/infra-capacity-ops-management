# Mục tiêu
UI11: một đợt giao diện toàn app nữa (chủ sản phẩm chọn trên thẻ 25/12/2026 11:14), mục tiêu critique trung bình 35/40 (đang 30,6).
Điểm mất đều ở mọi tiêu chí (3/4 gần khắp nơi, thấp nhất nhất quán 2,65 và tối giản 2,8), nên sửa nền chung trước, rồi sửa theo báo cáo từng phần. Một PR, tự merge (uỷ quyền 24/12 23:15 cho chuỗi này), sau đó chấm lại ĐÚNG MỘT lần.
Nguồn: `/mnt/project-files/critique/2026-12-25/P1a…P9b.md` (cột "One point higher" + mục Priority issues).
# Ngoài phạm vi
Đổi công thức / ngưỡng / cách tính mức; việc đang chờ chủ sản phẩm (khoá tài khoản, HA host lỗi chặn kiểm tra trước, overcommit trong SLA, đích KPI, chuyển kênh cảnh báo, RTO bắt buộc, trả phiếu đã duyệt); cột DB mới; tính năng nghiệp vụ mới.
# Ràng buộc & quyết định
- D1 Huy hiệu tab / menu chỉ đếm việc mở trong Inbox: "5 việc", trung tính, KHÔNG mức, không "3 / 16". Mức của một chủ đề chỉ do câu kết luận nói. Chấm ở rail giữ.
- D2 Phạm vi vCenter + cluster + host nằm trong URL của trang đọc nó (khoá riêng `svc` / `scl` / `sh`, URL thắng pref nhưng không ghi pref, dùng replace, so deep link bằng `uiPageHash`); mở lại / chia sẻ ra đúng số. Đang lọc thì hiện chip "Đang lọc: … · Bỏ lọc". Nút Inbox ghi "toàn tổ chức" khi đang lọc.
- D3 Câu kết luận gọn: 20 px, 72ch; dải KPI không nhắc lại số đã có ở câu kết luận; dòng đầu danh sách ≤ 400 px từ đỉnh ở 1440.
- D4 Mọi lần tải file xong có toast nêu tên file; *Tải lại* có trạng thái bận và báo giờ đọc.
- D5 Lỗi khi ghi: hộp thoại có tên việc vừa hỏng + "Thử lại" (`uiFail`), không còn hộp không tiêu đề.
- D6 Bảng danh sách sắp xếp được có dấu hiệu sắp xếp khi chưa bấm.
- D7 Bộ lọc đã lưu dùng chung: ghim trang kèm bộ lọc trong URL, đặt tên, hiện ở menu và Ctrl K (pref `savedViews`).
- D8 (bỏ sau Gate 1) Hướng dẫn cạnh trang.
- D9 Bốn mức giữ nguyên nhãn (quy tắc 6), nhưng sự việc đứng trước mức ("Hỏng nguồn", "Quá hạn 66 ngày", "Hết hỗ trợ"); hàng có dấu mức thì không lặp pill nhưng vẫn có nhãn đọc được (sr-only).
- D10 Không giá trị thô tiếng Anh / mã enum trên màn hình; "cluster" (không "cụm"); phần trăm viết "29,2 %".
- D12 Mỗi chủ đề một mức: KPI / tổng quan lấy mức từ chính hàm dựng câu kết luận của trang; không đổi ngưỡng.
- D11 Kiểu chọn (select) không tự ghi khi đang di phím.
# Tiêu chí hoàn thành (kiểm chứng được)
- [ ] pytest toàn bộ pass (trừ ca phụ thuộc thứ tự có sẵn); pyflakes, node --check sạch
- [ ] 1440 + 390 px mọi trang: không lỗi JS, không cuộn ngang; ui_audit không xấu hơn main
- [ ] Mỗi mục trong báo cáo từng phần: đã sửa / không làm + lý do (bảng trả về của từng task)
- [ ] 18 lượt chấm lại, báo cáo trung thực
# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| T-00 | Nền chung D1–D8 (ui.js, app.js, home.js badge, scope, css) — Opus | — | TB | done |
| T-01…T-09 | Phần P1…P9 theo hai báo cáo của phần, `sonnet-coder`, file tách nhau | T-00 | TB (P2, P5: số liệu; P7: quyền; P8: tiền) | done |
| T-10 | Verify, Gate 2, /simplify, /security-review, PR, merge | T-01…T-09 | TB | done |
| T-11 | Chấm lại 18 lượt mù (30,6/40), sửa lỗi thật (UI11-b), tổng kết | T-10 | — | done |
# Hoãn
Xem mục *Mở* của từng tính năng trong `HISTORY.md`.
