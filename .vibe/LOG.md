# LOG
> **Uỷ quyền chủ SP 10/12:** mỗi bước lớn (N0, N1…N6) xong + kiểm chứng (pytest, /simplify, security review) thì tự tạo PR và merge vào main, không cần hỏi lại.
- 12/12 N3 đóng: N3-1…N3-5 + Gate 1/2, /simplify (N3-5) + security review (không phát hiện); chuyển N4.
- 12/12 N4 đóng: N4-1…N4-4 + Gate 1/2, /simplify (N4-4) + security review (không phát hiện); chuyển N5.
- 12/12 N5 đóng: N5-1…N5-3b + Gate 1/2, /simplify + security review (không phát hiện), PR #326; chuyển P1.
- 13/12 P1a: Excel _write_rows 2,2×, cmdb chuẩn hoá VM một lần + norm_ip cache; Gate 1/2; bỏ qua /simplify + security review (thay đổi nhỏ, không bề mặt mới).
- 13/12 P1b: menu cân đối (Bảo mật & tuân thủ, rollout → Sự cố, Hồ sơ chứng từ → Hợp đồng, nhóm tab Backup); Gate 2 F1 giữ Thông số host / HĐH guest ở Kiểm kê.
- 13/12 P1c-1: một mẫu chi tiết (hm-split + uiSheet, Tài chính hẹp = sheet toàn màn), chặn chưa lưu một nguồn uiDirty, detail_audit.js; Gate 2 F1–F5 sửa ở P1c-1b. Hoãn: uiPanelDialog xoá uiDirty của sheet bên dưới.
- 2026-12-13 P1c-2a: Datastore / Alarm / Nghẽn / Flex vấn đề / DR → khung phải; pytest 2822 pass, ui_audit 0, detail_audit 5 trang pass.
- 13/12 P1c-2b–2i: khung chung danh sách → chi tiết (uiListPage / uiSheetBar / uiLevelCmp), Gate 2 hai vòng sửa hết; critique 28→29→28, chủ sản phẩm chọn PR; pytest 2823 pass, detail_audit 16/16, ui_audit 0. Hoãn: gộp split shell 6 view, ciId datastore.
- 13/12 P1d: Gate 1 (F1 Blocker heatmap cùng nguồn `_units` của diagnose; cắt 6 biểu đồ) → 4 task Sonnet → Gate 2 (3 Major + 4 Minor sửa) → /simplify sửa (chưa sửa: helper heatmap chung với ctHmDraw, `uiChartBlock` cho khối chart + Xem bảng, endpoint gom sparkline mảng, infraSize giữ định dạng). pytest đầy đủ 2864 pass / 7 skip (trước sửa Gate 2, chỉ đổi diagnose + frontend; test liên quan chạy lại 63 pass); ui_audit 0; security review không phát hiện.
- 13/12 P1c-3: Gate 1 (1 Blocker F1, 6 Major) → D6 tiêu chí bàn làm việc, D7 ngoài danh sách; Nhật ký thay đổi bỏ khỏi P1c-3; 3-0 seed demo + uiOutOfList xong.
