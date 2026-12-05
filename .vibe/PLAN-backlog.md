# Rà soát tồn đọng (05/12/2026)
# Mục tiêu
Đóng các mục Deferred chỉ cần sửa code, nhỏ, kiểm chứng được; ghi rõ mục còn treo vì cần dữ liệu thật / quyết định chủ sản phẩm. Một PR.
# Đã kiểm (Explore 05/12): đã xong — builder `attrs.sophos` 2 agent (chọn agent mới nhất, có chủ đích).
# Làm trong PR này
| ID | Mục | Task | Rủi ro |
|----|-----|------|--------|
| 1 | `pdf_sandbox` thông báo "PDF" cho docx / xlsx (P-04 A2) | BL-1 | Thấp |
| 2 | `spend_file_text` dòng error không bao giờ thử lại → thử lại dòng error cũ hơn 7 ngày (dựa `extracted_at`, không cột mới; file hỏng thật thử tối đa mỗi tuần một lần) | BL-1 | TB |
| 4 | Serial trong Hồ sơ chứng từ chưa chuẩn hoá / chống trùng như tài liệu dự án → `norm_serial` | BL-1 | Thấp |
| 9 | `_like` chép ở `owners/service.py`, `mcp_server.py` → `shared/text.like_pattern` | BL-1 | Thấp |
| 5 | license assess bỏ qua quyền hết hạn (`validTo`) như `licensing/summary.py` | BL-2 | Cao (số license) |
| 6 | `seed_rule_sets` chạy mỗi lần đọc → một lần lúc khởi động | BL-2 | TB |
| 7 | Capacity / Xu hướng đọc `?q=` từ hash | BL-3 | Thấp |
| 8 | Nhật ký thay đổi lọc theo CI (`?ci=`) | BL-3 | Thấp |
| 11 | Hàm định dạng ngày riêng trong view → `uiDateTime` | BL-3 | Thấp |
| 12 | Tài liệu dự án: gợi ý nhà cung cấp (datalist từ danh sách NCC) | BL-3 | Thấp |
# Vẫn treo (lý do)
- Cần đo trên DB / NBU / production thật: độ phủ job vs catalog backup, catalog > 30k ảnh, dedupRatio theo job, phân bố MB/s, tỷ lệ phủ owner, cache tính sẵn Q-02 (chờ p95), pg_trgm cho tìm nội dung file (> ~20k file), SLP NetBackup.
- Cần chủ sản phẩm quyết: PDF danh mục dự án; truyền bộ lọc so sánh xuống file xuất (D30); chi phí backup / capacity bằng tiền (showback trong báo cáo); vị trí NBU primary / VCSA; đẩy lại cấu hình mua sắm sau duyệt.
- Lớn / đổi hành vi: bật lọc so sánh tải lại cả chi tiết dự án; collector đủ datastore cho VM nhiều datastore; dọn blob xếp hàng cho leader; mục cài đặt về mặc định khi PUT null (chưa xác định được chỗ).
- Đã ghi PR cũ, chưa đụng: chạy song song 2 truy vấn XDR; CFG- single-flight; cờ tabs Trang chủ trong MENU; sheet Thêm dùng chung menu tài khoản.
# Tiêu chí
- [ ] pytest toàn bộ pass; test số cụ thể cho license hết hạn (quy tắc 11), retry filetext, serial bundle, `?ci=`.
- [ ] tsc sạch; ui_audit 1440 + 390 các trang sửa.
