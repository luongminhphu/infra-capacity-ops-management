# Challenges — viết lại báo cáo Capacity

## Gate 1 vòng 1
- R-C1 [Blocker] Thuật ngữ nằm trong `_management_brief` (dùng chung web Điều hành / AI) và `capacity.py` typeLabel → Accepted: đổi chữ NGAY TRONG `_management_brief` (giữ khoá, web Điều hành đổi chữ theo — hỏi người dùng), rà docs trích câu cũ; nhãn finding cho bản Điều hành = bảng nhãn theo `type` ở tầng PDF, không đụng `capacity.py` / `core.js`. Danh sách từ cấm chốt ở R-01.
- R-C2 [Major] Thanh "đang dùng / thu hồi / còn trống" cộng sai → Accepted: lát thu hồi chỉ VM bật; VM tắt = dòng chữ riêng; test tổng = sức chứa theo ngưỡng; sửa câu "% dư địa RAM" cùng lỗi.
- R-C3 [Major] VM thu hồi ghép theo tên bỏ vCenter → Accepted: ghép `(vcenterKey, vm)` + test tên trùng (số đổi vì sửa lỗi — ngoại lệ C1).
- R-C4 [Major] Mốc render "trước" sai (không vcenterKey, không history) → Accepted: fixture gán vcenterKey + history thật; ma trận test 2 trang (history, include_storage, 6 khuyến nghị, hộp AI, tên dài, 3 / 12 / 30 cluster); giữ marker `exec-brief` cho hộp AI.
- R-C5 [Major] Luật thu gọn sơ đồ khối → Accepted: `pick_cluster_blocks(rows, ha, cap=8)` thuần + test; khối HTML / CSS flex (không SVG); thứ tự hy sinh khi tràn: xu hướng → 5 dòng → donut.
- R-C6 [Major] Chỉ màu → Accepted: mỗi khối `level_pill`; heatmap in số %; N+1 không đạt bằng chữ; Gate 2 xem ảnh xám.
- R-C7 [Major] Dòng thời gian rỗng / chồng → Accepted: chỉ tài nguyên hết trước, 3 mốc, ngoài trục gom "sau 3 năm", đã chạm → một câu, ghi "giả định"; thêm mốc "hạn đặt hàng" = chạm ngưỡng − 3 tháng (hằng số ghi chú, khớp câu "mua mất 8–12 tuần" của brief).
- R-C8 [Minor] Rec 5 trùng rec 6 / nhãn ưu tiên → Accepted: chỉ đổi tiêu đề ("N điểm vượt ngưỡng chờ xử lý"), giữ priority / thứ tự.
- R-C9 [Minor] Tham chiếu chéo, tên báo cáo → Accepted: giữ tên "Báo cáo Vận hành" / file / thẻ (ngoài phạm vi); sửa câu trỏ sang bảng N+1 khi R-04 đổi; đếm trang bằng pdfplumber.
- Q2 tiền → Deferred (kéo showback vào); thay bằng "≈ x máy chủ" (`host_equiv`). Q3 không history → ẩn hẳn delta. Q5 bản Kỹ thuật giữ một dòng kết luận + số quyết định. Q4 `cap` → mặc định 8, đổi khi có số production.

## Gate 2 (R-02..R-04) — xử lý ở R-06 sau R-05
- R-C10 [Major] Phụ lục B không giới hạn (3.000 VM → 107 trang) → Accepted: bỏ Phụ lục B khỏi PDF (đầy đủ ở Excel "Bảng đang xem" / CSV — ghi một dòng trỏ), Phụ lục C chỉ vượt ngưỡng + theo dõi, tối đa 200 dòng + đếm phần còn lại; test chặn trên số trang.
- R-C11 [Major] "N việc cần duyệt" đếm cả việc không cần quyết → Accepted: cờ `needsDecision` (cao / tb trừ R-crit "theo dõi"); decision_line chỉ đếm cờ này; thẻ không cần quyết: nhãn "Để theo dõi", không có ô Ý kiến; bỏ tiền tố lặp ở web ("Quyết định cần phê duyệt:") và bản Kỹ thuật; nối danh sách không để dấu chấm giữa.
- R-C12 [Major] Dòng thời gian chồng nhãn / vạch gây hiểu sai → Accepted: 3 nhãn 3 hàng; vạch chỉ trên hàng "Tăng vừa" (hoặc ghi "(tăng vừa)"); mid ≤ 3 → "Đã quá hạn đặt hàng"; test mid 2 / 5.
- R-C13 [Major] Bảng việc Kỹ thuật bỏ qua N+1 → Accepted: truyền ha_rows; cụm trượt N+1 → "Thêm 1 host dự phòng", ưu tiên cao.
- R-C14 [Major] host_equiv / "trả lại" cộng VM tắt → Accepted (ngoại lệ C1, sửa lỗi): dùng `reclaim["on"]`; dòng VM tắt nói trả lại ổ đĩa / license / backup; avg_host_ram × ram_overcommit_max.
- R-C15 [Minor] chữ: thẻ dự phòng khi lỗi "1/9 cụm chưa đạt" (sub "8 cụm còn lại đạt"); headline warn "Cần theo dõi", chỉ nêu việc đầu + "và N việc khác"; ô "+1 cụm" → vẽ khối; trang 1 dư chỗ → cap 9 / thêm phần; bảng 5 dòng ưu tiên host / cụm trước VM; thanh vượt ghi "vượt {x}"; tiêu đề xu hướng theo độ dài dữ liệu ("{n} ngày qua" khi < 12 tháng) → Accepted.
- R-C16 [Minor] compact không giới hạn → Accepted: tối đa ~14 dòng + "+N cụm ở Báo cáo Kỹ thuật"; test 40 cụm / 30 lỗi.
- R-C17 [Minor] code / CSS chết, .stat-ico ở bản Kỹ thuật → Accepted.
- Q2 nhãn web Điều hành ("Mã đối soát", "Compliance") → Deferred (web ngoài phạm vi; ghi PR). Q3 gộp thẻ cùng tập cụm → Accepted đơn giản: R-cluster bỏ khi trùng tập cụm với R-over / R-ha.
