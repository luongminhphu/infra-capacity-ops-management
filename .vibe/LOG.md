# LOG
> **Uỷ quyền chủ SP 10/12:** mỗi bước lớn (N0, N1…N6) xong + kiểm chứng (pytest, /simplify, security review) thì tự tạo PR và merge vào main, không cần hỏi lại.
- 13/12 P1 đóng (P1a–P1d, P1c-3): Gate 1 + Gate 2 hai vòng, /simplify (P1c-3h) sửa 8 điểm, security review không phát hiện, pytest 2864 pass / 7 skip; gộp vào HISTORY "P1"; tiếp N6.
- 13/12 P1e đóng: Gate 1 + Gate 2 hai vòng, /simplify (E-08), rà bảo mật tay; gộp vào HISTORY "P1e".
- 13/12 UG1 đóng: Gate 1 (F1–F10 nhận hết) + Gate 2 (F1 cảm ứng, F2 pixelRatio, F3 code chết, F4 tên dài, F7 test thời gian sửa; F5/F6 hoãn), ảnh Playwright trước / sau 1440 + 390 + cảm ứng; gộp HISTORY "UG1".

- 13/12 TL đóng: Gate 1 + Gate 2 hai vòng, /simplify, rà bảo mật tay, pytest 2874 pass / 7 skip; gộp HISTORY "TL".
- 14/12 Prompt-audit cấu hình Claude Code: chỉ sửa chữ trong CLAUDE.md / cowork.md / 5 skill (dữ kiện cũ, quy tắc giao việc), không đụng code → bỏ Gate 1 / Gate 2 và pytest.
- 14/12 OW: Gate 1 (F1 có owner = có owner_email, F2 trả ownerName/ownerEmail thô, F3 lọc theo email + 'Chưa có owner' / 'Chưa gán hệ thống', F5/F6, Q1 thêm Owner vào sheet VM thiếu agent; F4 ghi tài liệu) + Gate 2 (F1 bỏ giá trị lọc không còn trong dữ liệu — làm chung vc/cl/sys/own, F2, F3 test; F4 thứ tự sắp xếp chấp nhận). /simplify: CSS chung `.ag-filters select`; hoãn: gom biểu thức owner của owners.js / entity.js về một helper, `systems_of_vms` (chỉ hệ thống active = đổi hành vi).
- 14/12 X đóng (X1–X4): X1 / X2 sửa nhỏ rõ nguyên nhân → bỏ Gate; X3 Gate 1 + Gate 2 + /simplify + security review; X4 chỉ CSS + 1 thẻ bọc → bỏ Gate 1, Gate 2 (F1 footer, F2, F3 → đổi sang thẻ bọc `.page-chrome`), ui_audit 1440 / 390 sạch; gộp HISTORY "X".
- 14/12 AG: bắt đầu; Opus tự sửa (≈5 file nhỏ), Gate 1 + Gate 2 không bỏ (số tuân thủ).
- 14/12 AG: Gate 1 (F1–F5, F2 offline Rejected) + Gate 2 (F1–F4 sửa, F5 hoãn).
- 14/12 AG /simplify: biến `day` thay `rank[1]`, gom lambda test thành `_cell`; bỏ qua: builder lưu timestamp đầy đủ (đổi D-AG4, CI ghi lại mỗi lượt).
- 14/12 AG: pytest 2889 pass / 7 skip; security review không phát hiện; PR mở, chờ duyệt.

- 14/12 DR R1–R2 đóng (#345, #346), gộp HISTORY "DR R1–R2". R3 bắt đầu (uỷ quyền merge); không quyền mới — `Global.Licenses` là quyền ghi.
- 14/12 R3 Gate 1: BLOCK (F1 keyId) → sửa plan, F1–F8 nhận, Q1–Q4 hoãn (không có vCenter thật). Task R3-1..R3-4.
- 14/12 R3-1..R3-3 xong (Sonnet), test mục tiêu 117 pass; Opus: key hết hạn không vào đối chiếu, `parse_iso` public. R3-4 đang làm; Gate 2 phần backend chạy song song.
- 14/12 R3-4 xong (Sonnet; ui_audit license + reclaim 1440/390 sạch). Gate 2 vòng 1 backend PASS WITH CONCERNS, F1–F8 sửa (Opus), F8 nạp VM hoãn.
- 14/12 R3 /simplify (4 góc) → R3-S: UTC naive + timeutil, `vclicense.idle` cho Dọn rác (không đọc kiểm kê), `assess.vmware_entitled`, OBJECTS một bảng, showback.js nhánh chung, demo dạng bảng, host_names một lần. Bỏ: key_level vẫn tự parse hạn (test gọi dict trần); `report` vẫn dùng get_latest_combined (cache sẵn).
- 14/12 R3 Gate 2 vòng 2 PASS WITH CONCERNS: F1–F4 sửa (Opus), test R3 29 pass.
- 14/12 R3: pytest toàn bộ 2969 pass / 7 skip (19 phút); rà bảo mật tay (không route ghi, route GET có feature + auth, escape đã soát ở Gate 2 v2, key không lưu / log); gộp HISTORY "DR R3".

- 14/12 VL bắt đầu: Gate 1 (C-01…C-08) đã chạy lúc chờ lượt; plan + RESOLVE chép từ `vm-lookup/`.
- 14/12 VL T-00: vm_card ấm 18–23 ms / nguội 411 ms ở demo 206 VM → không chế độ gọn. VL-1 (backend) + VL-2 (frontend) giao Sonnet song song (không chung file).- 14/12 VL Gate 2: PASS WITH CONCERNS; F1–F6, F8 sửa (4 test mới), F4 phần uuid / F7 / F8 nháy hoãn.
- 14/12 VL /simplify: sửa EN_AGENT→CMP_CELL, uiWide, enOwnerRows / enCoverageHref / enCoverPill, card_block(brief) thay detail(), agent_sources cache, bỏ id thừa. Hoãn: endpoint xem trước gọn, chỉ mục tìm kiếm dựng sẵn, hit cùng dạng config, tra theo instanceUuid, cờ datastore chính trong CMDB, gộp index IP vào vm_ip.py.
- 14/12 VL /security-review: không lỗ hổng; infra / agents không theo cờ module — giống thẻ host / trang agent hiện có, giữ nguyên.
