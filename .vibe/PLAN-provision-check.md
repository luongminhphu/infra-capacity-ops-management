# Mục tiêu
Đối soát VM cấp mới: phiếu SDP "VM Provisioning" (kind new_vm, `itsm_request_line`) ↔ VM thật (liên kết strong `itsm_request_ci`).
# Quyết định chủ sản phẩm (01/12/2026)
- Kiểm: tài nguyên (vCPU / RAM / Disk lệch ngưỡng), IP + HĐH (IP vCenter / IPAM khớp phiếu, IP trùng / ngoài subnet), backup (có trong NetBackup sau N ngày nếu phiếu
  yêu cầu) + giám sát (monitoring / Sophos), owner + hệ thống (VM thuộc hệ thống của dự án trên phiếu).
- Hiển thị: tab "Đối soát cấp mới" trong Nhu cầu hạ tầng, Inbox (phiếu đóng mà VM lệch / chưa có sau 14 ngày), khối trên thẻ VM, PDF / Excel ở Trung tâm báo cáo.
- Thứ tự (đổi 01/12/2026): làm ngay sau Quản lý dự án PR1, TRƯỚC UI/UX hiện đại hoá.
# Tái dùng
`itsm/link.py` (link_vms, vm_requests, WINDOW_AFTER), `correlation/` (quy tắc + Inbox xcheck — cân nhắc làm quy tắc X07…), `vm_ip.attach`, `dr/` backup_image_state,
`endpoint` ep_vm_match, `owners` system_members, `ipam`.
# Việc tiếp: Gate 1 (Fable) khi tới lượt.

# Thiết kế (đề xuất — Gate 1, 01/12/2026)
- D1 Module `backend/app/itsm/fulfil.py`: `check(line, vm, ctx) -> points` THUẦN + `report(db, filters)` = một nguồn số cho tab, PDF, Excel, khối thẻ VM, quy tắc X07.
  Đầu vào theo lô (không N+1): phiếu `new_vm` + dòng (`itsm_request_line`), liên kết strong `itsm_request_ci` → CI VM, snapshot VM mới nhất (vCPU / RAM / disk / HĐH),
  IP (`vm_ip.attach` + `net_iface`), `ipam_network` (subnet), `ip_binding` (IP trùng), backup (`backup_image_state` / `dr` theo `nbu_client_key`), Sophos (`ep_vm_match`),
  `system_members`.
- D2 Điểm kiểm mỗi dòng (mỗi điểm: ok / lệch / thiếu dữ liệu / không áp dụng — phiếu không ghi thì "không áp dụng"):
  tài nguyên: vCPU, RAM bằng đúng; disk lệch ≤ 10 % (tổng disk provisioned); IP: IP phiếu ∈ IP thật của VM, IP thuộc subnet phiếu / IPAM, IP không gán cho máy khác;
  HĐH: so `norm_text` (họ HĐH: windows / rhel / ubuntu… qua `os_classify` nếu có); backup: phiếu yêu cầu → VM có bản backup khôi phục được trong N = 7 ngày sau khi VM xuất hiện;
  giám sát: phiếu yêu cầu → có Sophos agent (nguồn duy nhất đang có — câu hỏi Gate 1); owner: VM thuộc hệ thống của phiếu (`itsm_request.system_id`).
- D3 Trạng thái phiếu: Đang xử lý (chưa resolved) · Đạt · Lệch (≥ 1 điểm lệch) · Chưa thấy VM (resolved + 14 ngày, không có liên kết strong) · Thiếu dữ liệu.
- D4 Inbox / sự kiện: quy tắc đối soát `X07` trong `correlation/rules.py` đọc kết quả `fulfil` (Ctx nạp một lần) → finding mỗi phiếu lệch / chưa thấy VM; có cài đặt ngưỡng, bỏ qua, Inbox `xcheck`, sự kiện như các quy tắc khác. Không tạo nguồn Inbox mới.
- D5 Giao diện: tab "Đối soát cấp mới" trong Quy hoạch → Nhu cầu hạ tầng (`itsm.js`, `routes.js`): bảng phiếu (mã SDP + liên kết, dự án, VM + IP — quy tắc 9, các điểm dạng glyph + nhãn, trạng thái `uiPill`), lọc trạng thái / tháng; khối trên thẻ VM (mở rộng `vm_requests`).
- D6 Báo cáo: `report_provision.py` (PDF) + `excel_provision.py`, `/api/itsm/provision[.pdf|.xlsx]` (`get_current_user` + feature itsm), `exports.py` + Trung tâm báo cáo nhóm Quy hoạch & Sizing (quy tắc 10).
- D7 Không đổi schema (tính khi đọc; X07 dùng bảng finding sẵn có). Test số liệu cụ thể cho `check` (quy tắc 11).
# Task dự kiến
V-01 `fulfil.py` + test · V-02 X07 + API + PDF / Excel + exports · V-03 giao diện tab + thẻ VM + docs.

# Quyết định chủ sản phẩm (01/12/2026, lượt 2)
- Q1 giám sát: chủ sản phẩm có Zabbix → làm PR nguồn Zabbix TRƯỚC (`.vibe/PLAN-zabbix.md`); điểm giám sát = VM có host Zabbix đang bật (khớp tên / IP).
- Q2 chấm lúc bàn giao: snapshot đầu tiên sau `resolved_at` (thay đổi sau đó không làm Lệch).
- Q3 Inbox: phiếu đóng trong 60 ngày (tham số quy tắc X07).
- Q5 backup: chỉ kiểm khi phiếu yêu cầu (đọc yes/no/không rõ); không yêu cầu / không rõ → "không áp dụng"; yêu cầu → có bản khôi phục được (trước 7 ngày sau bàn giao = "chờ").

# Thiết kế sau Gate 1 (chốt 01/12/2026 — xem CHALLENGES-provision-check.md)
- Chấm theo thời điểm bàn giao: số liệu VM = snapshot đầu tiên có VM đó sau `resolved_at` (không có → snapshot mới nhất nếu VM xuất hiện sau resolved, ghi `basis`).
- Phiếu: kind new_vm, `counted()`, bỏ phiếu huỷ / từ chối (CLOSED_WORDS của annual). Trạng thái: Đang xử lý · Đạt · Lệch · Chờ (trong 7 ngày sau bàn giao, cho backup) · Chưa thấy VM (resolved + 14 ngày, dòng có tên, không liên kết nào) · Chưa ghép được (weak / không tên / qty > 1 / nhiều CI strong = mơ hồ) · Đã thu hồi (CI retired) · Thiếu dữ liệu.
- Điểm: vCPU / RAM bằng đúng; disk chỉ báo khi THIẾU > 10 % so với phiếu (diskProvGB gồm swap); IP: tập token IPv4 của phiếu ⊆ IP của VM (net_iface + ip chính), không đọc được → không áp dụng; subnet chỉ khi ip_network đọc được; HĐH họ (hàm phân loại licensing); backup chỉ khi phiếu yêu cầu (yes / no / không rõ); giám sát = attrs.zabbix.monitored (độ tin cậy medium ghi rõ; nguồn monitoring không ok → không áp dụng); owner = thông tin, không tính Lệch.
- X07 (warn, gom nhóm Inbox, subject_kind "ci", subject `req:<id>|<line>`), tham số days = 60; CHECK ck_xcheck_rule_v4 + v3 → RETIRED_CHECKS; nguồn itsm chưa nạp xong / virtualization không ok → None. Chỉ Lệch + Chưa thấy VM vào Inbox.
# Task
V-00 Zabbix theo dõi (Z-02 F1–F5) · V-01 `itsm/fulfil.py` + test + demo · V-02 X07 + schema CHECK + API + PDF / Excel + exports · V-03 giao diện tab + thẻ VM + docs.
