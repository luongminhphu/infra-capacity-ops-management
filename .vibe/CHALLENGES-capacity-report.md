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
