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
- 14/12 GD: bắt đầu (Zabbix item.get / trend.get, chủ SP duyệt ngoại lệ); Gate 1 + Gate 2 bắt buộc (client nguồn, schema, tiền).
- 14/12 GD Gate 1: BLOCK → F1–F6 vào D-GD3..6, F3 loại hệ thống quan trọng Deferred.
- 14/12 GD-1 done (Sonnet, 29 test, Opus đọc diff: ok); GD-2 giao Sonnet.
- 14/12 GD-2 done (Sonnet; Opus sửa _items OR → IN + registry config_backup); GD-3 Opus tự làm (reclaim + test + tài liệu).
- 14/12 GD Gate 2: PASS WITH CONCERNS, F1–F6 sửa (Opus).
- 14/12 GD /simplify (4 góc): sửa trend trả (out, lỗi), dùng lại version của collect(), bỏ value_avg / freeGB / ciId / need_trend mặc định / mục gd chết ở ops_alerts, _slow_burn + worst + enPct/enVal. Hoãn: wildcard search item.get (chưa kiểm trên Zabbix thật), linear_forecast dùng chung (đổi biên 7 ngày / 3650 ngày), đọc attrs bằng JSON path SQL, upsert thay delete+insert, gộp cổng trend_at nguồn/dòng, hiện metrics_note trên trang Nguồn, FACETS/INCIDENT_SOURCES suy từ SOURCE_LABELS, SLA bỏ nguồn không phải gián đoạn (cần chủ SP).
- 14/12 GD security review: không phát hiện (quy tắc 1, token, XSS, Excel, không route mới).
- 14/12 GD pytest 2917 pass / 7 skip (20 phút); PR mở, chờ chủ SP duyệt (chưa có uỷ quyền merge).
