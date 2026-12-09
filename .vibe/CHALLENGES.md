# CHALLENGES — Tuân thủ agent: việc hoãn (đợt 2)

## C-01 [Major] candidates mất sau mỗi lần đồng bộ (Gate 1 F1)
- Quyết định: Accepted → D3 (collector mang theo, builder so state + candidates, test 2 vòng). B-03.
## C-02 [Major] Mốc "pending 6 giờ" không tồn tại; trùng báo Sophos; build() quá nặng (F2, F4)
- Quyết định: Accepted → D1 (min first_seen, bỏ Sophos, `column_stats`, alert_key ổn định). Pending một phần (sổ CI kẹt sau build đầu): Deferred — lỗi job cmdb, không riêng agent.
## C-03 [Major] D2 ba chỗ phải sửa cùng lúc (F3) + số xem trước sai nghĩa (F5)
- Quyết định: Accepted → D2, B-02 (rule_hit name_exact, appliance_rules đọc action mặc định exclude, RuleBody, test biên 255).
## C-04 [Minor] additive + stored_text cho cột mới (F6)
- Quyết định: Accepted → D3. Ứng viên chỉ tên VM (giống Sophos) — giữ.
