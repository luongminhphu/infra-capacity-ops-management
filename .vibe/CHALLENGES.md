# CHALLENGES — Tuân thủ agent: việc hoãn (đợt 2)

## C-01 [Major] candidates mất sau mỗi lần đồng bộ (Gate 1 F1)
- Quyết định: Accepted → D3 (collector mang theo, builder so state + candidates, test 2 vòng). B-03.
## C-02 [Major] Mốc "pending 6 giờ" không tồn tại; trùng báo Sophos; build() quá nặng (F2, F4)
- Quyết định: Accepted → D1 (min first_seen, bỏ Sophos, `column_stats`, alert_key ổn định). Pending một phần (sổ CI kẹt sau build đầu): Deferred — lỗi job cmdb, không riêng agent.
## C-03 [Major] D2 ba chỗ phải sửa cùng lúc (F3) + số xem trước sai nghĩa (F5)
- Quyết định: Accepted → D2, B-02 (rule_hit name_exact, appliance_rules đọc action mặc định exclude, RuleBody, test biên 255).
## C-04 [Minor] additive + stored_text cho cột mới (F6)
- Quyết định: Accepted → D3. Ứng viên chỉ tên VM (giống Sophos) — giữ.
## C-05 [Major] Pod cũ đọc quy tắc include thành exclude (Gate 2 F1)
- Quyết định: Rejected — cả tính năng (bảng std_agent_*, `agents.appliance_rules.*`) chưa có trên main; pod cũ trong rollout không có quy tắc appliance nào. Ghi vào mô tả PR: rollback về trước PR này thì xoá quy tắc include.
## C-06 [Major] Khoá Inbox chứa số đếm (F2)
- Quyết định: Accepted, đã sửa: key = (agents, code, level).
## C-07 [Minor] rule_counts thiếu toolsGuestFullName / guestId (F3)
- Quyết định: Deferred — số xem trước đếm thừa VM Proxmox không có guestFullName; cần lưu đủ chuỗi HĐH vào attrs CI (đổi builder). Có từ trước với os_contains.
## C-08 [Minor] Cảnh báo quá rộng không bật cho include (F4); F5 chi phí Inbox
- Quyết định: F4 Accepted — ghi chú khi include đưa vào ≥ 20 VM. F5 chấp nhận (cache 60 s).
