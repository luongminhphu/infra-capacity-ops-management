# CHALLENGES — VP-1 (Gate 1: PASS WITH CONCERNS)
- C-01 [Major] p90 theo từng giờ bỏ sót việc lệch giờ và chốt tháng: Accepted → D3, D5 (khung bận nhất mỗi ngày + chặn theo đỉnh).
- C-02 [Major] 6 giờ / ngày cho qua VM bị mù 75 % ngày: Accepted → 40 / 48 khung.
- C-03 [Major] 14 ngày đầu mất đề xuất, item mở bị xoá ngày 7, KPI tụt: Accepted (b) → D8; tụt KPI ghi trong tài liệu và mô tả PR (chủ sản phẩm đã được báo 14 ngày đầu).
- C-04 [Major] VM cuối danh sách không bao giờ được đo; perf lỗi: Accepted một phần → tính từ bảng, log số VM bị cắt, tách hai số ở D7. Giữ lượt riêng: hết giờ thì chỉ mất CPU, không đụng Nghẽn.
- C-05 [Minor] bẫy đơn vị × 100, trùng tên, đổi vCPU, dọn bảng, registry: Accepted.
- C-06 [Minor] cắt 1 vCPU là nhiễu: Accepted → số chẵn, giảm ≥ 2.
- C-07 [Minor] Proxmox / import: Accepted → D6.
- Gate 2 (PASS WITH CONCERNS): F1 [Major] trả lại vCPU cũ làm sống lại đề xuất: Accepted, xoá dòng của mức khác. F2 pod cũ thiếu `cpuHistory`, F3 `_collecting` vô hạn (chặn 45 ngày), F4 trùng khoá, F5 timeout lượt CPU: Accepted. F6 CPU tức thời ở rà soát owner; Q1 VM tắt theo lịch đêm: Deferred VP-2.
- Q2 VM đang nghẽn hoặc có limit: Deferred VP-3; lời khuyên nhắc kiểm CPU limit.
