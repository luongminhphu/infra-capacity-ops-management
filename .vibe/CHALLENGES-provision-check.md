# Gate 1 — PLAN-provision-check (Fable, 01/12): BLOCK
- F1 Blocker X07 bị CHECK ck_xcheck_rule_v3 chặn → Accepted: thay đổi schema (rủi ro Cao) — CHECK _v4 + v3 vào RETIRED_CHECKS; subject_kind "ci", subject `req:<id>|<line>`.
- F2 Blocker so với VM hiện tại, không cửa sổ → Accepted: chấm theo thời điểm (chờ Q2), X07 chỉ xét phiếu đóng trong N ngày (chờ Q3), VM retired = "Đã thu hồi".
- F3 Blocker "Chưa thấy VM" báo nhầm → Accepted: trạng thái "Chưa ghép được" (weak / không tên / qty > 1) không vào Inbox; lọc counted() + CLOSED_WORDS; nhiều CI strong = "mơ hồ".
- F4 Major disk diskProvGB gồm swap → Accepted: spike đo tỷ lệ; mặc định chỉ báo khi THIẾU so với phiếu.
- F5 Major chữ tự do → Accepted: bộ đọc ba trạng thái (IP tập token, subnet chỉ khi ip_network đọc được, backup yes/no/không rõ, HĐH dùng hàm phân loại licensing); "không đọc được" không bao giờ là lệch; bỏ "IP trùng máy khác" (I01 đã có).
- F6 Major giám sát ≠ Sophos → chờ Q1.
- F7 Major X07 trong correlation → Accepted: check() thuần trên dữ liệu Ctx đã nạp; nguồn phụ không ok → rule trả None; mức warn; gom nhóm Inbox; trễ một vòng owner ghi rõ; detail chỉ điểm lệch.
- F8 Minor owner luôn đúng → Accepted: hiển thị thông tin, không tính Lệch.
- F9 Minor demo / quyền → Accepted: seed ca Đạt / Lệch / Chưa thấy VM; tab áp OwnerScope theo ci; thẻ VM đọc một CI.
- Q1/Q2/Q3/Q5: hỏi chủ sản phẩm. Q4/Q6: spike trên DB demo (không có DB thật).

# Gate 2 — V-01 + V-02 (Fable, 01/12): PASS WITH CONCERNS → V-02b
- F1 Major read_backup phủ định → Accepted: phủ định trước; bỏ "backup" khỏi _YES; giám sát nhận "Có (Zabbix)".
- F2 Major IP tập con → Accepted: diff chỉ khi giao rỗng; giao một phần = ok + ghi chú; bỏ token là địa chỉ mạng của /n.
- F3 Major backup_image_state 8 ngày → Accepted: đọc backup_image (còn hạn) lọc theo client key của VM đang xét.
- F4 Major lỗi fulfil dừng cả vòng xcheck → Accepted: try quanh _load_itsm phần provision, log, provision = None.
- F5 Major nguồn phụ không ok → Accepted: X07 trả None khi nguồn backup / monitoring đã cấu hình mà không ok (report trả usable).
- F6 Major thẻ VM tải cả bảng → Accepted: lọc theo VM, load nhận usable từ ngoài (Ctx.fam_ok), chia lô in_, tab mặc định since 12 tháng.
- F7 Major seed_demo chỉ kiểm ITSM demo → Accepted: thêm điều kiện vCenter demo.
- F8 Minor disk 0 → nodata. F9 Minor restrict trước lọc status / month. F11 Minor IP chính qua vm_ip; PDF liệt kê thêm "Chưa ghép được"; month theo giờ VN.
- F10 Minor rollout hai pod → ghi vào mô tả PR.
- Q1 (Opus chốt): điểm tài nguyên / HĐH chỉ Lệch khi CẢ snapshot bàn giao lẫn snapshot mới nhất đều lệch (sửa VM sau báo → tự hết; nâng cấu hình sau đó không tạo Lệch vì bàn giao đã đạt).
- Q2: X07 bật mặc định (chủ sản phẩm muốn Inbox); ghi tài liệu cách tắt quy tắc ở Cài đặt → Quy tắc đối soát.
