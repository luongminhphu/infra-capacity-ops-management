# Mục tiêu
Làm các việc "để sau" của đợt 28/11 (báo cáo tổng kết https://claude.ai/artifact/3iM9K4BbUnk6yJ31WFgqKT), mỗi nhóm một PR.
# Ngoài phạm vi
- 3 quyết định chờ chủ sản phẩm (License VMware Opex/Capex, đơn giá trong kịch bản chia sẻ, quyền PVE ≤ 8) — không tự đổi.
- X06 nhánh "đổi cấu hình VM": cần mẫu `VmReconfiguredEvent.configSpec` từ vCenter thật (C-68) — không làm được trong container.
# Ràng buộc & quyết định
- D1: CHALLENGES cũ (C-1..C-161) ở `.vibe/archive/2026-11-28-dot-5-capsize-ux/`; challenge mới đánh số tiếp từ C-162.
- D2: PR-F1 (sửa nhỏ) không Gate 1; PR-F3 / PR-F4 có Gate 1.
# Tiêu chí hoàn thành
- [ ] Mỗi PR: `cd backend && python -m pytest tests -q` pass; Gate 2; ui_audit nếu sửa giao diện.
# Task
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| T-40 | (PR-F1) Link thẻ cluster ở bảng Điểm sức khoẻ + Lệch cấu hình; reclaim.py dùng usage thô + một dòng / VM (khớp cột "Thu hồi được"); Proxmox phân biệt 500 "agent bận" (stale) với "không có agent"; Sizing: không ★ khi profile không vừa VM, giữ hệ số bảo vệ storage khi lưu ở chế độ không local | TB | todo |
| T-41 | (PR-F2) Pill qua map / wrapper (AI_*, LIC_*, ITSM_STATUS_TONE, MW_STATE, EN_SEV, fwTone, bkPill, spPill, licPill…): đúng 4 chữ MASTER hoặc uiTag; mở rộng test tĩnh bắt map | TB | todo |
| T-42 | (PR-F3) Dự báo Kế hoạch năm sau theo (vCenter, cluster): itsm/annual.py + planning.fulfilment / forecast + chuỗi lịch sử theo khoá cặp; snapshot `clusters` theo label | Cao (số kế hoạch, tiền) | todo |
| T-43 | (PR-F4) Sizing → "Tạo hồ sơ giải pháp từ kịch bản" (module BOM, quyền Chi phí như sol_case) | TB | todo |
