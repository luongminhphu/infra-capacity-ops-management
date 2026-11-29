# Mục tiêu (người dùng 30/11 — plan đầy đủ viết sau khảo sát)
Làm lại báo cáo PDF Sizing cho dự án mới: 3–4 trang, lập luận chặt (nhu cầu → giả định → tính toán → phương án → khuyến nghị), có hình minh hoạ, đề xuất tối ưu góc nhìn hạ tầng (thẻ + hình Hiện tại → Sau khi tối ưu, dùng chung với Capacity / Backup).

# Ràng buộc đã chốt
- Lấp đầy trang (người dùng 30/11): mỗi trang ≥ 85 % vùng in, lấp bằng thông tin có ích (theo R-09 Capacity); test đo bằng pdfplumber.
- Không đổi công thức sizing (`sizing.py`, `sizing_advisory.py` — quy tắc 3 / 11); số "sau khi tối ưu" là hàm thuần của dữ liệu, không bịa (bài học R-07 / B-C3).
