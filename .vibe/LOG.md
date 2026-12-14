# LOG
> **Uỷ quyền chủ SP 10/12:** mỗi bước lớn (N0, N1…N6) xong + kiểm chứng (pytest, /simplify, security review) thì tự tạo PR và merge vào main, không cần hỏi lại.
- 13/12 P1 đóng (P1a–P1d, P1c-3): Gate 1 + Gate 2 hai vòng, /simplify (P1c-3h) sửa 8 điểm, security review không phát hiện, pytest 2864 pass / 7 skip; gộp vào HISTORY "P1"; tiếp N6.
- 13/12 P1e đóng: Gate 1 + Gate 2 hai vòng, /simplify (E-08), rà bảo mật tay; gộp vào HISTORY "P1e".
- 13/12 UG1 đóng: Gate 1 (F1–F10 nhận hết) + Gate 2 (F1 cảm ứng, F2 pixelRatio, F3 code chết, F4 tên dài, F7 test thời gian sửa; F5/F6 hoãn), ảnh Playwright trước / sau 1440 + 390 + cảm ứng; gộp HISTORY "UG1".

- 13/12 TL đóng: Gate 1 + Gate 2 hai vòng, /simplify, rà bảo mật tay, pytest 2874 pass / 7 skip; gộp HISTORY "TL".
- 14/12 Prompt-audit cấu hình Claude Code: chỉ sửa chữ trong CLAUDE.md / cowork.md / 5 skill (dữ kiện cũ, quy tắc giao việc), không đụng code → bỏ Gate 1 / Gate 2 và pytest.
- 14/12 OW: Gate 1 (F1 có owner = có owner_email, F2 trả ownerName/ownerEmail thô, F3 lọc theo email + 'Chưa có owner' / 'Chưa gán hệ thống', F5/F6, Q1 thêm Owner vào sheet VM thiếu agent; F4 ghi tài liệu) + Gate 2 (F1 bỏ giá trị lọc không còn trong dữ liệu — làm chung vc/cl/sys/own, F2, F3 test; F4 thứ tự sắp xếp chấp nhận). /simplify: CSS chung `.ag-filters select`; hoãn: gom biểu thức owner của owners.js / entity.js về một helper, `systems_of_vms` (chỉ hệ thống active = đổi hành vi).
- 14/12 X1 ký tự điều khiển → 500 khi xuất Excel (P1e Mở 1): `excel_style.xl_text` dùng ở `_write_rows` / `ext_cell` / `/api/export/xlsx`; sửa lỗi nhỏ rõ nguyên nhân, ngoài vùng nhạy cảm → bỏ Gate 1 / Gate 2. Còn ~140 `ws.append` trực tiếp ở các excel_*.py chưa qua helper.
- 14/12 X2 `test_pdf_fill[backup-diagnose-pdf]` fail cuối ngày VN: tái hiện bằng time-machine (23:10 VN → trang 2 lấp 0,79) — gốc là `page-break-inside:avoid` trên cả khối chẩn đoán (cỡ khối theo đồng hồ demo). Sửa báo cáo: chỉ giữ liền phần đầu khối; kiểm 4 mốc giờ (23:10, 23:50, 00:05, 13:00 VN) đều đạt. Sửa nhỏ rõ nguyên nhân → bỏ Gate 1 / Gate 2.
- 14/12 X3 Gate 1 (Fable): PASS WITH CONCERNS, F1–F8 nhận hết (CHALLENGES X3). X3-1 backend `GET /api/changes/{id}` + test, X3-2 khung giao diện (detail_audit + ui_audit 1440/390 sạch). Dừng theo yêu cầu chủ SP (ưu tiên cột Owner); còn Gate 2, /simplify, pytest toàn bộ.
