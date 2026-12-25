# Điều hành, tổng quan Capacity / Backup (ghi đè MASTER)

- Mở bằng **khối kết luận** (cùng câu với hộp “Tổng kết — vấn đề & quyết định” của PDF Vận hành) — trang Điều hành từ 23/12/2026: câu
  “Capacity <mức>, nhưng <n cluster / hệ thống> và <mảng> <MỨC>”; dưới câu là tên đối tượng và số sự kiện từng mảng, cột phải là chi tiết capacity; điểm trừ chỉ ở bảng Điểm sức khoẻ.
- Sau đó: danh sách quyết định **xếp hạng** (số thứ tự = mức ưu tiên, chỉ dùng số khi thật sự là thứ hạng) →
  điểm sức khoẻ (ma trận cluster × thành phần, 5 thấp nhất + cluster không chịu được mất 1 host, *Xem thêm*; hệ thống gập) → dải 4 KPI có bullet bar →
  dự phóng RAM theo công suất vật lý (tiêu đề là kết luận, một ngưỡng 100 %, không dải 80–100 vì dải đó là % overcommit; tự mở khi có mốc trong
  12 tháng hoặc đã vượt và không lọc) → phần gập `#execMore`: so sánh vCenter, cluster và lịch sử.
  (critique 23/12/2026: người duyệt phải thấy quyết định trước số liệu nền; BD-1 25/12/2026.)
- KPI “0 việc” không tô màu xanh cỡ lớn; số 0 dùng mực thường.
- Khi chưa đủ lịch sử: một dòng giải thích + mốc dự kiến có biểu đồ, không để khối rỗng cao nửa màn hình.
- Trang Backup: chart dẫn là job lỗi mỗi đêm theo nguyên nhân + disk pool; số job theo kết quả và dung lượng TB là 2 biểu đồ riêng trong khối gập, không hai trục.
