# Gate 1 — PLAN-endpoint-match (Fable, 01/12)
- F1 Blocker: triệu chứng prod chỉ ra cmdb / xcheck không chạy hoặc P01 tạm dừng → Accepted: E-00 tự chẩn đoán trên trang (không có quyền prod); vẫn làm E-01..E-04 theo yêu cầu chủ sản phẩm.
- F2 Major LAA loại MAC KVM → Accepted G2.
- F3 Major ghép chỉ bằng IP → Accepted G3.
- F4 Major tên duy nhất bị hạ → Accepted G3(b).
- F5 Major I01 chết → Accepted G4.
- F6 Major ba biểu diễn → Accepted G5.
- F7 Major máy trạm VM Windows 10 → Accepted G6.
- F8 Minor luật hoà / chỗ ghi bảng / pending → Accepted G3, G5.
- F9 Minor ghim → Accepted G7.
- F10 Minor P07 stale, IPAM đếm đôi → Accepted G3.

# Gate 2 — E-02..E-04 (Fable, 01/12)
- F1 Major ck_xcheck_rule_v2 bị pod cũ thêm lại → Accepted dạng runbook trong mô tả PR (cùng cơ chế v1→v2 đã chạy): sau rollout kiểm pg_constraint; trước rollback xoá finding P06/P07.
- F2 Major match O(E×V) → Accepted: chỉ mục.
- F3 Major kết quả cũ không xoá / orphans / khoá index → Accepted.
- F4 Minor kpi / profile đọc attrs → Accepted: đọc ep_vm_match.
- F5 Minor ghim phân giải khác → Accepted.
- F6 Minor P07 với pinned → Accepted: bỏ qua pinned.
- F7 Minor P06 đếm 5 → Accepted.
- F8 Minor scope candidates, ghim máy trạm, lọc "Chưa tính" → Accepted.
- Q1 pending → coverage None → Accepted. Q2 savepoint → Accepted.
