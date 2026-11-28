# Gate 1 — báo cáo review 28/11 (vòng 1)
## C-01 [Major] B1 trích sai dòng → Accepted: sửa báo cáo, chỉ `collect()`; brief sẽ cấm đổi `_compute` + test hai lần gọi liên tiếp.
## C-02 [Major] Đ1 quá to, rủi ro sai → Accepted: tách Đ1a (lỗi, Gate 2 cho B1 / B3) / Đ1b (link); O5 xuống nợ kỹ thuật; O3 kiểm backend; L6 / L9 đi cùng URL của O1 ở Đ2.
## C-03 [Major] P6 không đáng → Accepted: bỏ.
## C-04 [Major] F1 thiếu dữ liệu nền → Accepted: M, Cao, chỉ Inbox đợt đầu.
## C-05 [Major] L1 CI retired → Accepted: chỉ chuyển khi CI active.
## C-06 [Major] Rủi ro nhạy cảm bị đánh thấp (F4, F6, F7, P5, P8, L8, Proxmox) → Accepted: ghi vào bảng đợt.
## C-07 [Minor] B2 phóng đại → Accepted: ghi "lỗi tiềm ẩn", xếp sau.
## C-08 [Major] P2 phụ thuộc now → Accepted: khoá + TTL, chỉ làm nếu đo thấy chậm.
## C-09 [Major] Đ3 chưa đo → Accepted: spike đo trước.
## C-10 [Minor] Thiếu phụ thuộc, F12 → Accepted: thêm cột phụ thuộc; F12 chỉ báo cáo tháng.
## Q1 địa chỉ chuẩn → Opus quyết: CI id; `/api/ci/{id}` trả `entity`. Q2 cluster theo vCenter (cmdb vc_key) → Đ2. Q3 ack / assign mồ côi do B1 → kiểm trong Đ1a.
# Gate 2 Đ1a
## C-12 [Major] collect() đọc lại _cache có thể None khi invalidate() chen → Accepted, Opus sửa: trả _capped(_grouped(items)) từ giá trị _compute.
## C-13 [Minor] enTimeline .catch bắt lỗi vẽ + vẽ vào thẻ đã đổi → Accepted, Opus sửa: .then(render, fail) + mount.dataset.enCi.
## C-14 [Minor] maybe_read_vcsa hợp đồng commit → docstring cập nhật. Test nhánh hàng cũ / TLS test xoá bảng → Deferred (full suite pass).
## C-15 [Minor] palette lỗi mạng khi có kết quả cục bộ → Deferred. Q1 khoá grp| đổi khi nhóm đổi → Deferred (hành vi sẵn có).
# Gate 2 Đ1b
## C-16 [Major] /api/incidents/assignees là danh bạ (UPN = email) → Accepted (b): `/api/incidents/{iid}/assignees`, 404 khi caller không thấy sự cố (`_hidden_sources`), chỉ người thấy được nguồn đó; act(assign) kiểm người nhận thấy được sự cố.
## C-17 [Major] uiReplaceHash sau await ghi đè URL khi đã rời trang → Accepted: so hash đầu hàm sau mỗi await.
## C-18..C-21 [Minor] assignee cũ bị xoá khi submit; act tải 500 user + chép truy vấn Inbox; VM đã loại link 404; _ome_block lặp + type hint → Accepted hết.
## C-16 ghi chú: ẩn nguồn chỉ theo công tắc tính năng toàn cục → danh sách người nhận = mọi user full-scope (giống Inbox). Chấp nhận (app nội bộ); lọc theo vai trò từng người → Deferred.
