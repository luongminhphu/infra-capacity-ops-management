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
