# Mục tiêu
UI10: một đợt đổi bố cục để người dùng tới việc chính nhanh hơn, làm được nhiều mục một lần, không đọc sai trạng thái. Thước đo: điểm critique trung bình 9 phần, từ 29,8/40 hướng tới 35 (chủ sản phẩm chọn trên thẻ 25/12; không cam kết đạt).
Nguồn: 18 báo cáo `/mnt/project-files/critique/2026-12-24/luot-3/P<n>a.md`, `P<n>b.md` (cột "One point higher" + "Priority issues"), trừ điểm #429 đã sửa.
# Ngoài phạm vi
- Khoá / xoá tài khoản (auth + schema), HA host lỗi có chặn "Kiểm tra trước thay đổi" không, overcommit có tính vào SLA không, đích của KPI, dời kênh gửi cảnh báo, bắt buộc RTO + biên bản khi diễn tập Đạt, trả phiếu đã duyệt về chờ duyệt: chờ chủ sản phẩm.
- Đổi màu, font, công thức capacity / tiền / điểm sức khoẻ, cột DB, client nguồn dữ liệu.
# Quyết định
- D1 Một phần = một worktree + một brief; 9 phần không sửa chung file view. `ui.js`, `app.js`, `routes.js`, `index.html`, `tokens/base/components/shell/marks.css` chỉ Opus sửa (U0). Phần cần helper mới thì ghi vào báo cáo, Opus thêm. CSS của phần: khối cuối `modules.css`, có ghi tên phần.
- D2 Trang dài: thứ tự kết luận → việc cần làm / danh sách → phần phụ gập (`<details>`) hoặc tab con có trong URL. Không bỏ thông tin; chỗ gập phải có số mục trên tiêu đề.
- D3 Điện thoại 390 px: kết luận và dòng đầu của danh sách nằm trong màn hình đầu (≤ 844 px); bộ lọc phụ, xuất, tải lại gộp một nút.
- D4 Hàng loạt dùng API có sẵn, gọi tuần tự từng mục, báo n xong / m lỗi kèm tên mục lỗi, mục lỗi vẫn được chọn. Chỉ thêm route khi không có cách đảo / ghi an toàn; route thêm phải có quyền như route đơn lẻ, tối đa 200 mục, test. Tiền và gửi duyệt không làm hàng loạt.
- D5 Mức trạng thái khác nhau cho cùng đối tượng: nêu tên phép đo cạnh mức ("Điểm sức khoẻ", "vCenter: đỏ"), không đổi cách tính mức.
- D6 Chưa khai / chưa đo ≠ thiếu / an toàn: tủ chưa khai kW, license chưa khai, Opex chưa tới ngày bắt đầu. Chỉ đổi nhãn qua một hàm dùng chung cho web + PDF + Excel; `level` / `status` / `result_hash` giữ nguyên (C-01, C-02).
- D7 Chấm lại đúng một lần, hai người chấm độc lập mỗi phần, báo điểm thật.
# Tiêu chí hoàn thành
- [ ] Mỗi trang ở 390 px: dòng đầu danh sách ≤ 844 px (đo bằng script, bảng trước / sau); ui_audit không cuộn ngang, không lệch hàng.
- [ ] Các trang License, Kế hoạch nâng cấp, Flex, Vòng đời, Dữ liệu & dung lượng ở 1440 px ngắn hơn ≥ 40 % khi mới mở.
- [ ] Thao tác hàng loạt chạy được với ≥ 2 mục, gồm ca một mục lỗi.
- [ ] pytest pass, pyflakes sạch, Gate 2 không Blocker, security review.
# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| U0 | Nền chung: thanh lưu báo "Đã lưu" + "Bỏ thay đổi", toast đóng khi đổi trang, số mức trên tab mục, gộp thanh lọc ở điện thoại, Enter vào chi tiết, Esc đóng một lớp, chạy hàng loạt `uiRunMany` | — | TB | done |
| U1 | Trang chủ, Điều hành, KPI, Lịch hạn, thẻ đối tượng | U0 | Cao (inbox) | done |
| U2 | Capacity + Sức khoẻ hạ tầng | U0 | TB | done |
| U3 | Backup + Kho backup & DR | U0 | TB | done |
| U4 | Sự cố & thay đổi | U0 | TB | done |
| U5 | Mô phỏng, Nhu cầu, License | U0 | Cao (license) | done |
| U6 | Kiểm kê + Trung tâm dữ liệu | U0 | Cao (nhãn tủ) | done |
| U7 | Owner + Bảo mật | U0 | TB | done |
| U8 | Tài chính | U0 | Cao (tiền) | done |
| U9 | Báo cáo + Cài đặt | U0 | Cao (gửi ra ngoài) | done |
| U10 | Gộp, test, Gate 2, bảo mật, merge, chấm lại | U1–U9 | — | todo |
# Hoãn
Mục *Mở* của UI9 trong `HISTORY.md`.
